"""Approve from GitHub: every proposal is mirrored as an issue on the demo repo, showing the exact calls.

A `/approve` comment from a GitHub login listed in GAVEL_GITHUB_APPROVERS goes through the same gate as the console's
Approve button (actions switch on, proposal open or failed), and the decision log records the GitHub login, which
GitHub has verified, instead of a typed name. `/reject <reason>` rejects. Comments from anyone else are answered and
ignored. GAVEL then posts the outcome back to the issue and closes it once the proposal is settled.

Off unless DEMO_APP_REMOTE and GAVEL_GITHUB_APPROVERS are both set. Uses the gh CLI, like the cleanup PR.
"""

import json
import logging
import re
import subprocess
from collections.abc import Callable

from gavel import pr_writer, times

log = logging.getLogger("gavel.github")
TITLE_PREFIX = "GAVEL proposal"
SETTLED = ("executed", "rejected", "superseded")
PASSED = ("ok",)


def repo_of(remote: str) -> str | None:
    m = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?/?$", remote or "")
    return m.group(1) if m else None


def parse_command(body: str) -> tuple[str, str] | None:
    """`/approve` or `/reject <reason>` on the comment's first non-empty line; anything else is not a command."""
    line = next((ln.strip() for ln in (body or "").splitlines() if ln.strip()), "")
    m = re.match(r"^/(approve|reject)\b\s*(.*)$", line, re.IGNORECASE)
    return (m.group(1).lower(), m.group(2).strip()) if m else None


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, list):
        return "[" + ", ".join(_fmt(v) for v in value) + "]"
    return str(value)


def issue_title(p: dict, flag: str) -> str:
    what = f"ship {p['winner_key']}" if p["recommendation"] == "ship" else p["recommendation"].replace("_", " ")
    return f"{TITLE_PREFIX} #{p['id']}: {what} on {flag}"


def issue_body(p: dict, flag: str, approvers: tuple[str, ...], simulated: bool) -> str:
    d = p["decision"]
    rule = d["fired_rule"]
    lines = [f"GAVEL proposes **{issue_title(p, flag).split(': ', 1)[1]}** (proposal #{p['id']}). "
             "Nothing happens until an allowed person approves.", "",
             f"**Verdict:** {d['verdict']}. **Rule that fired:** {rule['text']} (`{rule['compiled']}`)", ""]
    passed = [c["check"] for c in d.get("checks", []) if c["status"] in PASSED]
    if passed:
        lines += [f"**Safety checks passed first:** {', '.join(passed)}", ""]
    lines += ["**Evidence, read from Flagsmith (GAVEL computes none of it):**"]
    lines += [f"- `{e['field']}` = {_fmt(e['value'])} ({e['source']})" for e in d["evidence"]]
    lines += ["", "**What approving does, exactly these steps in order:**"]
    for i, c in enumerate(p["planned_calls"], 1):
        if c["kind"] == "flagsmith":
            lines.append(f"{i}. Flagsmith API call: `{c['method']} {c['path']}` with body `{json.dumps(c['body'])}`")
        else:
            branch = pr_writer.branch_name(c["body"]["flag"], c["body"]["keep"], p["id"])
            lines.append(f"{i}. git, not a Flagsmith call: a cleanup PR on `{branch}` deleting "
                         f"{', '.join(c['body']['delete'])} and keeping {c['body']['keep']}")
        if c.get("undo"):
            undo = c["undo"]
            lines.append(f"   To reverse (GAVEL does not run this): {undo['what']}"
                         + (f" `{undo['cli']}`" if undo.get("cli") else ""))
    lines += ["", "**To approve,** comment `/approve`. **To reject,** comment `/reject <reason>`.",
              f"Allowed approvers: {', '.join('@' + a for a in approvers)}. The approval goes through the same gate as "
              "the GAVEL console: if `gavel_actions_enabled` is off in Flagsmith, it is refused."]
    if simulated:
        lines += ["", "Traffic in this demo is simulated; every Flagsmith call is real."]
    return "\n".join(lines)


def _gh(*args: str) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])} failed: {r.stderr.strip()[:300]}")
    return r.stdout


class GitHubApprovals:
    """approve(proposal_id, actor, payload) and reject(...) return (ok, message); they are the console's own paths."""

    def __init__(self, store, settings_loader, approve: Callable, reject: Callable, flag_of: Callable,
                 simulated: Callable = lambda flag: False, gh: Callable = _gh):
        self.store, self.settings_loader = store, settings_loader
        self.approve, self.reject, self.flag_of, self.simulated, self.gh = approve, reject, flag_of, simulated, gh

    def enabled(self, settings) -> str | None:
        return repo_of(settings.demo_app_remote) if settings.github_approvers else None

    def tick(self) -> None:
        settings = self.settings_loader()
        repo = self.enabled(settings)
        if not repo:
            return
        for p in self.store.proposals_with_status("open"):
            if p["env_key"] == settings.env_key and not self.store.github_issue(p["id"]):
                self._open_issue(repo, p, settings.github_approvers)
        for issue in self.store.open_github_issues():
            p = self.store.proposal(issue["proposal_id"])
            if p["status"] in ("open", "failed"):
                self._read_comments(issue, p, settings.github_approvers)
                p = self.store.proposal(issue["proposal_id"])
            self._report(issue, p)

    def _open_issue(self, repo: str, p: dict, approvers: tuple[str, ...]) -> None:
        flag = self.flag_of(p)
        out = self.gh("issue", "create", "-R", repo, "--title", issue_title(p, flag),
                      "--body", issue_body(p, flag, approvers, self.simulated(flag)))
        url = out.strip().splitlines()[-1]
        self.store.add_github_issue(p["id"], repo, int(url.rstrip("/").rsplit("/", 1)[-1]), url)
        log.info("proposal %s mirrored to %s", p["id"], url)

    def _comment(self, issue: dict, text: str) -> None:
        # GAVEL posts with the same account a person may approve with, so its own text never starts with "/".
        self.gh("issue", "comment", str(issue["number"]), "-R", issue["repo"], "--body", text.lstrip("/"))

    def _read_comments(self, issue: dict, p: dict, approvers: tuple[str, ...]) -> None:
        raw = self.gh("api", f"repos/{issue['repo']}/issues/{issue['number']}/comments?per_page=100")
        cursor = issue["last_comment_id"]
        for c in sorted(json.loads(raw or "[]"), key=lambda c: c["id"]):
            if c["id"] <= cursor:
                continue
            cursor = c["id"]
            cmd = parse_command(c.get("body", ""))
            if not cmd:
                continue
            login = (c.get("user") or {}).get("login", "")
            if login.lower() not in approvers:
                self._comment(issue, f"@{login} is not an allowed approver, so this was ignored. "
                                     f"Allowed: {', '.join('@' + a for a in approvers)}.")
                continue
            kind, reason = cmd
            actor = f"@{login} (GitHub)"
            payload = {"via": "github", "comment_url": c.get("html_url"), "reason": reason or None}
            ok, message = (self.approve if kind == "approve" else self.reject)(p["id"], actor, payload)
            self._comment(issue, (f"Approved by {actor}. Running exactly the steps above now." if kind == "approve"
                                  else f"Rejected by {actor}.") if ok else f"Not accepted: {message}")
            if ok:
                break
        self.store.update_github_issue(p["id"], last_comment_id=cursor)
        issue["last_comment_id"] = cursor

    def _report(self, issue: dict, p: dict) -> None:
        status = p["status"]
        if status == issue["reported_status"] or status in ("open", "approved", "executing"):
            return
        rows = self.store.log_rows(proposal_id=p["id"])
        if status == "executed":
            pr = next((r["payload"] for r in reversed(rows) if r["kind"] == "applied"
                       and r["payload"].get("step") == "pr"), {})
            approved = next((r["at"] for r in rows if r["kind"] == "approved"), None)
            verified = next((r["at"] for r in rows if r["kind"] == "verified" and r["payload"].get("step") == "complete"),
                            None)
            took = (f" {(times.parse(verified) - times.parse(approved)).total_seconds():.3f} s after the approval"
                    if approved and verified else "")
            text = (f"Done. Flagsmith confirmed the experiment completed{took}, read back with "
                    f"`flagsmith:get_experiment`. Cleanup PR: {pr.get('url') or pr.get('patch') or 'not opened'}.")
        elif status == "failed":
            stop = next((r for r in reversed(rows) if r["kind"] in ("error", "blocked")), None)
            why = (stop["payload"].get("reason") or stop["payload"].get("message")) if stop else "unknown"
            text = f"The run stopped: {why}. Nothing retries on its own; comment `/approve` again to run the remaining steps."
        elif status == "rejected":
            who = next((r["actor"] for r in reversed(rows) if r["kind"] == "rejected"), "someone")
            text = f"Rejected by {who}. GAVEL does nothing further on this proposal."
        else:
            text = "Superseded: Flagsmith's numbers changed the verdict, so this proposal can no longer be approved."
        self._comment(issue, text)
        settled = status in SETTLED
        if settled:
            self.gh("issue", "close", str(issue["number"]), "-R", issue["repo"])
        self.store.update_github_issue(p["id"], reported_status=status, closed=int(settled))
