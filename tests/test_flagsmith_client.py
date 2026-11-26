"""Flagsmith client handling: every odd state Flagsmith can return is typed, not an exception or a guess."""

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
import pytest
import respx

from gavel.flagsmith import refresh as refresh_mod
from gavel.flagsmith.reads import Reader, connect, results_state
from gavel.flagsmith.types import FlagsmithRefused, FlagsmithUnavailable
from gavel.flagsmith.writes import Writer
from gavel.store import Store

API = "http://fs.test"
ROOT = f"{API}/api/v1/environments/ENV/experiments/7"


def run(coro):
    return asyncio.run(coro)


# reads (MCP)


@dataclass
class _Text:
    text: str
    type: str = "text"


@dataclass
class _Result:
    content: list
    is_error: bool = False


class FakeSession:
    def __init__(self, replies: dict):
        self.replies, self.calls = replies, []

    async def call_tool(self, name, args):
        self.calls.append((name, args))
        reply = self.replies[name]
        if isinstance(reply, _Result):
            return reply
        return _Result([_Text(json.dumps(reply))])


def test_results_null_before_any_refresh_is_a_state_not_an_error():
    reader = Reader(FakeSession({"get_experiment_results": {"results": None}}))
    results = run(reader.results("ENV", 7))
    assert results is None
    assert results_state(results) == "none"


def test_payload_null_while_computing_is_pending():
    pending = {"results": {"as_of": None, "payload": None, "is_final": False, "refresh_requested_at": "x"}}
    reader = Reader(FakeSession({"get_experiment_results": pending}))
    assert results_state(run(reader.results("ENV", 7))) == "pending"


def test_final_results_are_recognised():
    final = {"results": {"as_of": "t", "payload": {"metrics": []}, "is_final": True}}
    reader = Reader(FakeSession({"get_experiment_results": final}))
    assert results_state(run(reader.results("ENV", 7))) == "final"


def test_reads_pass_the_environment_key_argument_mcp_expects():
    session = FakeSession({"get_experiment_exposures": {"exposures": {"payload": {"excluded_identities": 3}}}})
    run(Reader(session).exposures("ENV", 7))
    assert session.calls == [("get_experiment_exposures", {"environment_api_key": "ENV", "experiment_id": 7})]


def test_mcp_tool_error_raises_refused_with_the_message():
    session = FakeSession({"get_experiment": _Result([_Text("Experiment not found")], is_error=True)})
    with pytest.raises(FlagsmithRefused, match="not found"):
        run(Reader(session).experiment("ENV", 7))


# writes (Admin API)


@respx.mock
def test_refresh_202_is_accepted():
    respx.post(f"{ROOT}/results/refresh/").mock(return_value=httpx.Response(202, json={}))
    out = run(Writer(API, "KEY").refresh("ENV", 7, "results"))
    assert out.state == "accepted"


@respx.mock
def test_refresh_429_reads_retry_after():
    respx.post(f"{ROOT}/results/refresh/").mock(
        return_value=httpx.Response(429, headers={"Retry-After": "212"}, json={"detail": "A refresh was requested recently."}))
    out = run(Writer(API, "KEY").refresh("ENV", 7, "results"))
    assert (out.state, out.retry_after) == ("throttled", 212.0)


@respx.mock
def test_refresh_400_results_final_is_the_terminal_state():
    respx.post(f"{ROOT}/exposures/refresh/").mock(
        return_value=httpx.Response(400, json=["Results are final for this completed experiment."]))
    assert run(Writer(API, "KEY").refresh("ENV", 7, "exposures")).state == "final"


@respx.mock
def test_403_is_refused_not_retried():
    respx.post(f"{ROOT}/results/refresh/").mock(return_value=httpx.Response(403, json={"detail": "no permission"}))
    with pytest.raises(FlagsmithRefused) as err:
        run(Writer(API, "KEY").refresh("ENV", 7, "results"))
    assert err.value.status == 403


@respx.mock
def test_5xx_is_unavailable():
    respx.post(f"{ROOT}/complete/").mock(return_value=httpx.Response(502, text="bad gateway"))
    with pytest.raises(FlagsmithUnavailable):
        run(Writer(API, "KEY").complete("ENV", 7, {"rollout_decision": "control"}))


@respx.mock
def test_connection_error_is_unavailable():
    respx.post(f"{ROOT}/results/refresh/").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(FlagsmithUnavailable):
        run(Writer(API, "KEY").refresh("ENV", 7, "results"))


@respx.mock
def test_second_complete_400_is_reported_as_not_transitioned():
    respx.post(f"{ROOT}/complete/").mock(return_value=httpx.Response(400, json=["Unable to transition experiment status."]))
    out = run(Writer(API, "KEY").complete("ENV", 7, {"rollout_decision": "control"}))
    assert out.status == 400 and not out.transitioned


@respx.mock
def test_complete_sends_the_rollout_decision_and_the_organisation_key():
    route = respx.post(f"{ROOT}/complete/").mock(return_value=httpx.Response(200, json={"status": "completed"}))
    out = run(Writer(API, "KEY").complete("ENV", 7, {"rollout_decision": "variant", "rollout_variant": 71}))
    request = route.calls[0].request
    assert request.headers["Authorization"] == "Api-Key KEY"
    assert json.loads(request.content) == {"rollout_decision": "variant", "rollout_variant": 71}
    assert out.transitioned


@respx.mock
def test_complete_without_a_decision_is_refused_by_flagsmith_2_295():
    # Observed on v2.295.2 (spike/verify_v2295_log.txt): {"rollout_decision": ["This field is required."]}
    respx.post(f"{ROOT}/complete/").mock(
        return_value=httpx.Response(400, json={"rollout_decision": ["This field is required."]}))
    out = run(Writer(API, "KEY").complete("ENV", 7, {}))
    assert out.status == 400 and not out.transitioned


# refresh ledger


def _store(tmp_path):
    return Store(tmp_path / "t.db")


@respx.mock
def test_ledger_blocks_a_second_refresh_inside_300_seconds(tmp_path):
    route = respx.post(url__regex=rf"{ROOT}/(results|exposures)/refresh/").mock(return_value=httpx.Response(202))
    store, writer = _store(tmp_path), Writer(API, "KEY")
    t = datetime(2026, 11, 26, 9, 0, tzinfo=UTC)
    first = run(refresh_mod.refresh_due(writer, store, "ENV", 7, t))
    second = run(refresh_mod.refresh_due(writer, store, "ENV", 7, t.replace(minute=4)))
    assert first == {"results": "accepted", "exposures": "accepted"}
    assert second == {"results": "not_due", "exposures": "not_due"}
    assert route.call_count == 2


@respx.mock
def test_ledger_survives_a_restart(tmp_path):
    respx.post(url__regex=rf"{ROOT}/(results|exposures)/refresh/").mock(return_value=httpx.Response(202))
    t = datetime(2026, 11, 26, 9, 0, tzinfo=UTC)
    run(refresh_mod.refresh_due(Writer(API, "KEY"), _store(tmp_path), "ENV", 7, t))
    reopened = _store(tmp_path)
    assert run(refresh_mod.refresh_due(Writer(API, "KEY"), reopened, "ENV", 7, t.replace(minute=2)))["results"] == "not_due"


@respx.mock
def test_ledger_honours_retry_after_from_a_429(tmp_path):
    respx.post(url__regex=rf"{ROOT}/(results|exposures)/refresh/").mock(
        return_value=httpx.Response(429, headers={"Retry-After": "60"}))
    store, t = _store(tmp_path), datetime(2026, 11, 26, 9, 0, tzinfo=UTC)
    run(refresh_mod.refresh_due(Writer(API, "KEY"), store, "ENV", 7, t))
    assert store.ledger("ENV", 7, "results")["next_allowed_at"].startswith("2026-11-26T09:01:00")


def test_unreachable_mcp_server_is_unavailable_not_a_crash():
    async def go():
        async with connect("http://127.0.0.1:9/mcp", "KEY"):
            pass

    with pytest.raises(FlagsmithUnavailable, match="cannot reach"):
        run(go())

