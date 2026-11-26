"""The cleanup PR: delete the losing variants and the flag lookup from the demo app.

The variants sit between `gavel:` marker comments, so the edit is mechanical. Two modes:
- No DEMO_APP_REMOTE: no git at all. The diff is written to data/cleanup-patches/<branch>.patch and labelled
  "not pushed" in the console. Nothing is committed anywhere.
- DEMO_APP_REMOTE set: the demo repo is cloned (or created and its main pushed first, so a PR has a base), the
  cleanup branch is committed and pushed, and `gh pr create` opens a real pull request against main.
"""

import difflib
import re
import shutil
import subprocess
from pathlib import Path

from gavel.config import ROOT

TEMPLATE = ROOT / "demo-app"
AUTHOR = ["-c", "user.name=GAVEL", "-c", "user.email=gavel@localhost"]


def _git(app: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(app), *AUTHOR, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip()


def branch_name(flag: str, keep: str, proposal_id: int) -> str:
    return f"gavel/{flag}-keep-{keep}-p{proposal_id}"


def title_for(flag: str, keep: str, delete: list[str]) -> str:
    return f"Remove losing {flag} variants ({', '.join(delete)}), keep {keep}"


def ensure_demo_app(app: Path, remote: str) -> None:
    """A working clone of the remote demo repo. If the remote is empty, seed it from the template and push main
    before anything else, so every cleanup branch has a base to open a PR against."""
    if (app / ".git").exists():
        _git(app, "fetch", "origin")
        _git(app, "checkout", "main")
        _git(app, "reset", "--hard", "origin/main")
        return
    app.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", remote, str(app)], capture_output=True, text=True, check=True)
    if not _git(app, "ls-remote", "--heads", "origin", "main"):
        shutil.copytree(TEMPLATE, app, dirs_exist_ok=True)
        _git(app, "checkout", "-B", "main")
        _git(app, "add", ".")
        _git(app, "commit", "-m", "Demo storefront with the experiments' variant code paths")
        _git(app, "push", "-u", "origin", "main")


def strip_variants(source: str, flag: str, keep: str) -> str:
    """Remove every variant block except `keep`, the flag lookup, and the switch."""
    out, lines, i = [], source.splitlines(), 0
    while i < len(lines):
        line = lines[i]
        m = re.search(rf"// gavel:(flag|variant|switch) {flag}(?: (\w+))? start", line)
        if not m:
            out.append(line)
            i += 1
            continue
        kind, variant = m.group(1), m.group(2)
        end = next(j for j in range(i + 1, len(lines)) if re.search(rf"// gavel:{kind} {flag}(?: \w+)? end", lines[j]))
        body = lines[i + 1:end]
        if kind == "variant" and variant == keep:
            out.extend(body)
        elif kind == "switch":
            indent = re.match(r"\s*", body[0]).group(0)
            if keep == "control":
                chosen = next(b for b in body if b.strip().startswith("return")).strip()
            else:
                # `if (variant === "bold") return boldButton();` becomes `return boldButton();`
                chosen = next(b for b in body if f'variant === "{keep}"' in b).strip().split(") ", 1)[1]
            out.append(indent + chosen)
        i = end + 1
        # Drop the blank line left behind a removed block.
        if kind != "switch" and not (kind == "variant" and variant == keep) and i < len(lines) and not lines[i].strip():
            i += 1
    text = "\n".join(out).rstrip() + "\n"
    if text.count("flagValue") == 1:  # only the import is left
        text = re.sub(r'^import \{ flagValue \} from "\./flags\.js";\n\n?', "", text, flags=re.M)
    return re.sub(rf"Experiment flag: {flag} \([^)]*\)\.", f"Shipped {keep}; experiment flag {flag} removed by GAVEL.", text)


def diff_for(flag: str, keep: str, source: str | None = None) -> tuple[str, str]:
    """The cleanup as a unified diff of the template file, plus git's shortstat wording."""
    path = f"src/{flag}.js"
    before = source if source is not None else (TEMPLATE / path).read_text(encoding="utf-8")
    after = strip_variants(before, flag, keep)
    diff = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                        fromfile=f"a/{path}", tofile=f"b/{path}"))
    lines = diff.splitlines()
    added = sum(1 for x in lines if x.startswith("+") and not x.startswith("+++"))
    removed = sum(1 for x in lines if x.startswith("-") and not x.startswith("---"))
    return diff, f"1 file changed, {added} insertions(+), {removed} deletions(-)"


def open_pr(app: Path, remote: str, flag: str, keep: str, delete: list[str], proposal_id: int, body: str,
            patch_dir: Path | None = None) -> dict:
    branch, title = branch_name(flag, keep, proposal_id), title_for(flag, keep, delete)
    if not remote:
        diff, stat = diff_for(flag, keep)
        out = (patch_dir or ROOT / "data" / "cleanup-patches") / (branch.replace("/", "_") + ".patch")
        out.parent.mkdir(parents=True, exist_ok=True)
        existed = out.exists()
        out.write_text(diff, encoding="utf-8")
        return {"branch": branch, "commit": None, "diff": diff, "stat": stat, "title": title, "pushed": False,
                "url": None, "already_existed": existed, "patch": out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT)
                else str(out)}
    ensure_demo_app(app, remote)
    existed = bool(_git(app, "ls-remote", "--heads", "origin", branch))
    if existed:
        _git(app, "fetch", "origin", branch)
        _git(app, "checkout", "-B", branch, f"origin/{branch}")
    else:
        _git(app, "checkout", "-B", branch, "main")
        target = app / "src" / f"{flag}.js"
        target.write_text(strip_variants(target.read_text(encoding="utf-8"), flag, keep), encoding="utf-8")
        _git(app, "add", ".")
        _git(app, "commit", "-m", title, "-m", body)
        _git(app, "push", "-u", "origin", branch)
    result = {"branch": branch, "already_existed": existed, "title": title, "pushed": True,
              "commit": _git(app, "rev-parse", "--short", branch), "diff": _git(app, "diff", "main", branch),
              "stat": _git(app, "diff", "--shortstat", "main", branch)}
    result["url"] = _open_pr(app, branch, title, body)
    _git(app, "checkout", "main")
    return result


def _open_pr(app: Path, branch: str, title: str, body: str) -> str:
    existing = subprocess.run(["gh", "pr", "list", "--head", branch, "--state", "all", "--json", "url", "--jq", ".[0].url"],
                              cwd=app, capture_output=True, text=True).stdout.strip()
    if existing:
        return existing
    r = subprocess.run(["gh", "pr", "create", "--head", branch, "--base", "main", "--title", title, "--body", body],
                       cwd=app, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh pr create failed: {r.stderr.strip()}")
    return r.stdout.strip().splitlines()[-1]


def close_demo_prs(app: Path, remote: str) -> list[str]:
    """Demo reset: close every open GAVEL cleanup PR from earlier takes, so the repo does not fill with rehearsals."""
    if not remote or not (app / ".git").exists():
        return []
    urls = subprocess.run(["gh", "pr", "list", "--state", "open", "--json", "url,headRefName", "--jq",
                           '.[] | select(.headRefName | startswith("gavel/")) | .url'],
                          cwd=app, capture_output=True, text=True).stdout.split()
    for url in urls:
        subprocess.run(["gh", "pr", "close", url, "--delete-branch", "--comment", "Closed by a demo reset."],
                       cwd=app, capture_output=True, text=True)
    # Proposal issues from the GitHub approval path belong to the old demo environment too.
    issues = subprocess.run(["gh", "issue", "list", "--state", "open", "--search", "GAVEL proposal in:title", "--json",
                             "url", "--jq", ".[].url"], cwd=app, capture_output=True, text=True).stdout.split()
    for url in issues:
        subprocess.run(["gh", "issue", "close", url, "--comment", "Closed by a demo reset."],
                       cwd=app, capture_output=True, text=True)
    return urls + issues
