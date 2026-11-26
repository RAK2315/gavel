"""The claims behind the hero moment: nothing writes without a live human approval, the actions switch stops a run,
a crash is finished exactly once, and the cleanup diff deletes exactly the losing code."""

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import replace

import pytest

from gavel import config, pr_writer
from gavel.executor import FLAGSMITH_WRITE_STEPS, Executor, approval_is_live, plan_calls
from gavel.flagsmith.switch import ActionsState
from gavel.flagsmith.types import CompleteOutcome
from gavel.github_approvals import GitHubApprovals, parse_command, repo_of
from gavel.store import Store

ENV = "ENV"
EXPERIMENT = {"id": 7, "status": "running",
              "feature": {"name": "checkout_cta",
                          "multivariate_options": [{"id": 71, "key": "bold"}, {"id": 72, "key": "minimal"}]}}
DECISION = {"verdict": "winning", "recommendation": "ship", "winner_key": "bold", "evidence": [],
            "fired_rule": {"id": "ship", "text": "Ship at 95%.", "compiled": "chance_to_win >= 0.95"}}
ON = ActionsState(True, "gavel_actions_enabled is on", "t")
OFF = ActionsState(False, "gavel_actions_enabled is off", "t")


class FakeFlagsmith:
    """Records every write and answers reads with the experiment's current state."""

    def __init__(self):
        self.writes: list[tuple] = []
        self.status = "running"

    def writer(self, *_):
        fake = self

        class W:
            async def complete(self, env, exp_id, body):
                fake.writes.append(("complete", env, exp_id, body))
                fake.status = "completed"
                fake.decision = body
                return CompleteOutcome(200, True, {})

        return W()

    @asynccontextmanager
    async def connect(self, *_):
        fake = self

        class R:
            async def experiment(self, env, exp_id):
                d = getattr(fake, "decision", {})
                return {**EXPERIMENT, "status": fake.status, **d}

        yield R()


@pytest.fixture
def world(tmp_path, monkeypatch):
    store = Store(tmp_path / "gavel.db")
    fs = FakeFlagsmith()
    settings = replace(config.load(), demo_app_remote="", crash_after="", db_path=tmp_path / "gavel.db")
    pr_calls = []

    def fake_open_pr(app, remote, flag, keep, delete, pid, body):
        pr_calls.append((flag, keep, pid))
        return {"branch": pr_writer.branch_name(flag, keep, pid), "commit": None, "stat": "", "title": "t",
                "pushed": False, "url": None, "diff": "", "already_existed": False}

    monkeypatch.setattr(pr_writer, "open_pr", fake_open_pr)
    switch = {"state": ON}
    ex = Executor(store, lambda: settings, writer_factory=fs.writer, connect=fs.connect, actions=lambda _s: switch["state"])
    obs = store.add_observation(ENV, 7, {"payload": {}}, {"payload": {}})
    pid = store.add_proposal(ENV, 7, obs, DECISION, plan_calls(ENV, EXPERIMENT, DECISION), "hash")
    return {"store": store, "fs": fs, "ex": ex, "pid": pid, "pr_calls": pr_calls, "switch": switch}


def approve(w, name="Sam"):
    w["store"].set_proposal_status(w["pid"], "approved")
    w["store"].log("approved", {}, actor=name, proposal_id=w["pid"], env_key=ENV, experiment_id=7)


def assert_every_write_had_a_live_approval(w):
    """Every intent row (the log entry written immediately before a call) must follow a live approval."""
    rows = w["store"].log_rows(proposal_id=w["pid"])
    for i, row in enumerate(rows):
        if row["kind"] == "intent":
            gate = [r for r in rows[:i] if r["kind"] in ("approved", "rejected", "error", "blocked")]
            assert gate and gate[-1]["kind"] == "approved", f"write without a live approval: {row}"


def kinds(w):
    return [r["kind"] for r in w["store"].log_rows(proposal_id=w["pid"])]


def test_planned_calls_are_one_flagsmith_write_and_one_git_step():
    calls = plan_calls(ENV, EXPERIMENT, DECISION)
    assert [(c["step"], c["kind"]) for c in calls] == [("complete", "flagsmith"), ("pr", "git")]
    assert calls[0]["body"] == {"rollout_decision": "variant", "rollout_variant": 71}
    assert [c["step"] for c in calls if c["kind"] == "flagsmith"] == list(FLAGSMITH_WRITE_STEPS)


def test_every_planned_step_says_how_a_person_reverses_it():
    exp = {**EXPERIMENT, "experiment_rollout": {"rollout_percentage": 100, "multivariate_feature_state_values": [
        {"multivariate_feature_option": 71, "percentage_allocation": 33.0},
        {"multivariate_feature_option": 72, "percentage_allocation": 33.0}]}}
    calls = plan_calls(ENV, exp, DECISION, project_id="4")
    assert calls[0]["undo"]["cli"] == ("flagsmith flag update checkout_cta --project 4 --environment ENV "
                                       "--weight bold=33 --weight minimal=33 --yes")
    assert "without merging" in calls[1]["undo"]["what"] and calls[1]["undo"]["cli"] is None
    # Without the experiment's split there is no command to show, never a guessed one.
    assert plan_calls(ENV, EXPERIMENT, DECISION)[0]["undo"]["cli"] is None


def test_keeping_control_completes_with_a_control_decision():
    calls = plan_calls(ENV, EXPERIMENT, {**DECISION, "recommendation": "rollback", "winner_key": "control"})
    assert calls[0]["body"] == {"rollout_decision": "control"}
    assert calls[1]["body"]["delete"] == ["bold", "minimal"]


def test_an_open_proposal_never_executes(world):
    asyncio.run(world["ex"].execute(world["pid"]))
    assert world["fs"].writes == [] and world["pr_calls"] == []
    assert_every_write_had_a_live_approval(world)


def test_status_approved_without_an_approval_row_writes_nothing(world):
    world["store"].set_proposal_status(world["pid"], "approved")
    asyncio.run(world["ex"].execute(world["pid"]))
    assert world["fs"].writes == []
    assert "blocked" in kinds(world)


def test_an_approved_proposal_runs_each_step_once(world):
    approve(world)
    asyncio.run(world["ex"].execute(world["pid"]))
    assert world["fs"].writes == [("complete", ENV, 7, {"rollout_decision": "variant", "rollout_variant": 71})]
    assert world["pr_calls"] == [("checkout_cta", "bold", world["pid"])]
    assert world["store"].proposal(world["pid"])["status"] == "executed"
    assert_every_write_had_a_live_approval(world)


def test_a_failed_proposal_is_not_retried_without_a_fresh_approval(world):
    approve(world)
    world["store"].set_proposal_status(world["pid"], "failed")
    world["store"].log("error", {"message": "boom"}, proposal_id=world["pid"], env_key=ENV, experiment_id=7)
    asyncio.run(world["ex"].reconcile())  # what gavel-api runs at every start
    asyncio.run(world["ex"].execute(world["pid"]))
    assert world["fs"].writes == []
    approve(world, "Sam again")
    asyncio.run(world["ex"].execute(world["pid"]))
    assert len(world["fs"].writes) == 1
    assert_every_write_had_a_live_approval(world)


def test_the_actions_switch_off_blocks_before_the_first_write(world):
    approve(world)
    world["switch"]["state"] = OFF
    asyncio.run(world["ex"].execute(world["pid"]))
    assert world["fs"].writes == []
    assert world["store"].proposal(world["pid"])["status"] == "failed"
    blocked = next(r for r in world["store"].log_rows(proposal_id=world["pid"]) if r["kind"] == "blocked")
    assert "actions are off in Flagsmith" in blocked["payload"]["reason"]


def test_a_switch_flip_mid_run_stops_at_the_next_step(world):
    approve(world)
    original = world["fs"].writer

    def flip_after_complete(*a):
        w = original(*a)
        inner = w.complete

        async def complete(*args):
            out = await inner(*args)
            world["switch"]["state"] = OFF  # someone turns GAVEL off in Flagsmith while the call is in flight
            return out

        w.complete = complete
        return w

    world["ex"].writer_factory = flip_after_complete
    asyncio.run(world["ex"].execute(world["pid"]))
    assert len(world["fs"].writes) == 1 and world["pr_calls"] == []
    assert kinds(world)[-1] == "blocked"
    # Reconcile at the next start leaves it alone: a blocked run waits for a person.
    world["switch"]["state"] = ON
    asyncio.run(world["ex"].reconcile())
    assert world["pr_calls"] == []


def test_reconcile_after_a_crash_finishes_exactly_once_when_the_call_had_landed(world):
    approve(world)
    store, pid = world["store"], world["pid"]
    # The process died after Flagsmith accepted complete but before GAVEL logged it applied.
    store.set_proposal_status(pid, "executing")
    store.log("intent", {"step": "complete"}, proposal_id=pid, env_key=ENV, experiment_id=7)
    world["fs"].status, world["fs"].decision = "completed", {"rollout_decision": "variant", "rollout_variant": 71}
    asyncio.run(world["ex"].reconcile())
    asyncio.run(world["ex"].reconcile())
    assert world["fs"].writes == []  # complete is not sent again
    assert len(world["pr_calls"]) == 1
    assert store.proposal(pid)["status"] == "executed"
    assert [r["payload"]["found"] for r in store.log_rows(proposal_id=pid) if r["kind"] == "reconciled"] == ["done"]


def test_reconcile_after_a_crash_sends_the_call_once_when_it_had_not_landed(world):
    approve(world)
    store, pid = world["store"], world["pid"]
    store.set_proposal_status(pid, "executing")
    store.log("intent", {"step": "complete"}, proposal_id=pid, env_key=ENV, experiment_id=7)
    asyncio.run(world["ex"].reconcile())
    asyncio.run(world["ex"].reconcile())
    assert len(world["fs"].writes) == 1 and len(world["pr_calls"]) == 1
    assert_every_write_had_a_live_approval(world)


def test_approval_is_live_only_until_an_error_or_block():
    class S:
        def __init__(self, kinds):
            self.rows = [{"kind": k} for k in kinds]

        def log_rows(self, proposal_id):
            return self.rows

    assert not approval_is_live(S([]), 1)
    assert approval_is_live(S(["proposal_raised", "approved", "intent"]), 1)
    assert not approval_is_live(S(["approved", "error"]), 1)
    assert approval_is_live(S(["approved", "error", "approved"]), 1)
    assert not approval_is_live(S(["approved", "blocked"]), 1)


# The cleanup diff, against the real demo-app template.

@pytest.mark.parametrize(("flag", "keep", "gone", "kept"), [
    ("checkout_cta", "bold", ["subtleButton", "controlButton"], ["boldButton"]),
    ("pricing_banner", "control", ["annual_first"], []),
])
def test_cleanup_diff_deletes_the_losing_code_and_the_flag_lookup(flag, keep, gone, kept):
    source = (pr_writer.TEMPLATE / "src" / f"{flag}.js").read_text(encoding="utf-8")
    after = pr_writer.strip_variants(source, flag, keep)
    assert "gavel:" not in after, "every marker block is resolved"
    assert "flagValue" not in after, "the flag lookup is removed"
    for name in gone:
        assert name in source and name not in after
    for name in kept:
        assert name in after
    diff, stat = pr_writer.diff_for(flag, keep)
    assert diff.startswith(f"--- a/src/{flag}.js") and "deletions(-)" in stat


def test_local_mode_writes_a_patch_and_runs_no_git(tmp_path, monkeypatch):
    def no_git(*a, **k):
        raise AssertionError("git must not run without DEMO_APP_REMOTE")

    monkeypatch.setattr(pr_writer, "_git", no_git)
    monkeypatch.setattr(pr_writer.subprocess, "run", no_git)
    out = pr_writer.open_pr(tmp_path / "app", "", "checkout_cta", "bold", ["control", "minimal"], 12, "body",
                            patch_dir=tmp_path / "patches")
    assert out["branch"] == "gavel/checkout_cta-keep-bold-p12" and out["pushed"] is False
    assert (tmp_path / "patches" / "gavel_checkout_cta-keep-bold-p12.patch").read_text(encoding="utf-8") == out["diff"]
    assert not (tmp_path / "app").exists()


class FakeGitHub:
    """Stands in for the gh CLI: records every call and serves the issue's comments."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.comments: list[dict] = []

    def __call__(self, *args):
        self.calls.append(args)
        if args[:2] == ("issue", "create"):
            return "https://github.com/me/storefront/issues/12\n"
        if args[0] == "api":
            return json.dumps(self.comments)
        return ""

    def say(self, login, body):
        self.comments.append({"id": len(self.comments) + 100, "user": {"login": login}, "body": body,
                              "html_url": f"https://github.com/me/storefront/issues/12#c{len(self.comments)}"})


@pytest.fixture
def gh_world(tmp_path):
    store = Store(tmp_path / "gavel.db")
    obs = store.add_observation(ENV, 7, {"payload": {}}, {"payload": {}})
    pid = store.add_proposal(ENV, 7, obs, DECISION, plan_calls(ENV, EXPERIMENT, DECISION), "hash")
    settings = replace(config.load(), env_key=ENV, demo_app_remote="https://github.com/me/storefront.git",
                       github_approvers=("rak2315",))
    approvals = []

    def approve_fn(proposal_id, actor, payload):
        approvals.append((proposal_id, actor, payload))
        return store.set_proposal_status(proposal_id, "approved", expect=("open", "failed")), "ok"

    gh = FakeGitHub()
    bot = GitHubApprovals(store, lambda: settings, approve_fn, lambda *a: (False, "no"), lambda p: "checkout_cta", gh=gh)
    return {"store": store, "pid": pid, "gh": gh, "bot": bot, "approvals": approvals}


def test_github_commands_are_only_slash_commands_on_the_first_line():
    assert parse_command("/approve") == ("approve", "")
    assert parse_command("  \n/Reject not enough data") == ("reject", "not enough data")
    assert parse_command("looks good, /approve") is None
    assert parse_command("/approved") is None
    assert repo_of("https://github.com/me/storefront.git") == "me/storefront"


def test_each_proposal_gets_one_issue_showing_the_exact_calls(gh_world):
    gh_world["bot"].tick()
    gh_world["bot"].tick()
    creates = [c for c in gh_world["gh"].calls if c[:2] == ("issue", "create")]
    assert len(creates) == 1
    body = creates[0][creates[0].index("--body") + 1]
    assert '"rollout_decision": "variant", "rollout_variant": 71' in body and "@rak2315" in body


def test_only_an_allowed_github_login_can_approve_and_only_once(gh_world):
    w = gh_world
    w["bot"].tick()
    w["gh"].say("stranger", "/approve")
    w["bot"].tick()
    assert w["approvals"] == [] and w["store"].proposal(w["pid"])["status"] == "open"
    w["gh"].say("RAK2315", "/approve")
    w["bot"].tick()
    w["bot"].tick()
    assert [(a[1], a[2]["via"]) for a in w["approvals"]] == [("@RAK2315 (GitHub)", "github")]
    assert w["store"].proposal(w["pid"])["status"] == "approved"


def test_a_settled_proposal_is_reported_and_its_issue_closed(gh_world):
    w = gh_world
    w["bot"].tick()
    w["store"].set_proposal_status(w["pid"], "rejected")
    w["store"].log("rejected", {}, actor="Sam", proposal_id=w["pid"], env_key=ENV, experiment_id=7)
    w["bot"].tick()
    assert ("issue", "close", "12", "-R", "me/storefront") in w["gh"].calls
    assert w["store"].open_github_issues() == []


def test_github_approval_is_off_without_an_approver_list(gh_world):
    w = gh_world
    w["bot"].settings_loader = lambda: replace(config.load(), github_approvers=())
    w["bot"].tick()
    assert w["gh"].calls == []
