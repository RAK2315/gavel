"""Reads through the official Flagsmith MCP server. The watch loop uses only these four tools."""

import json
from contextlib import asynccontextmanager
from typing import Literal

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from gavel.flagsmith.types import FlagsmithRefused, FlagsmithUnavailable

RESULTS_SOURCE = "flagsmith:get_experiment_results"
EXPOSURES_SOURCE = "flagsmith:get_experiment_exposures"


def results_state(results: dict | None) -> Literal["none", "pending", "ready", "final"]:
    """Flagsmith's own lifecycle for a results object: never refreshed, computing, computed, or final."""
    if results is None:
        return "none"
    if results.get("payload") is None:
        return "pending"
    return "final" if results.get("is_final") else "ready"


class Reader:
    def __init__(self, session):
        self.session = session

    async def _call(self, tool: str, env_key: str, **args) -> dict:
        try:
            res = await self.session.call_tool(tool, {"environment_api_key": env_key, **args})
        except Exception as e:  # transport errors from the MCP client have no common base class
            raise FlagsmithUnavailable("mcp", f"{tool} failed: {e}") from e
        text = res.content[0].text if res.content else ""
        if res.is_error:
            raise FlagsmithRefused(None, f"{tool}: {text[:300]}")
        try:
            return json.loads(text)
        except ValueError as e:
            raise FlagsmithRefused(None, f"{tool} returned non-JSON: {text[:200]}") from e

    async def list_experiments(self, env_key: str) -> list[dict]:
        return (await self._call("list_experiments", env_key)).get("results", [])

    async def experiment(self, env_key: str, experiment_id: int) -> dict:
        return await self._call("get_experiment", env_key, experiment_id=experiment_id)

    async def results(self, env_key: str, experiment_id: int) -> dict | None:
        return (await self._call("get_experiment_results", env_key, experiment_id=experiment_id)).get("results")

    async def exposures(self, env_key: str, experiment_id: int) -> dict | None:
        return (await self._call("get_experiment_exposures", env_key, experiment_id=experiment_id)).get("exposures")


@asynccontextmanager
async def connect(mcp_url: str, org_api_key: str):
    """One MCP session, authenticated with the Organisation API key, which the server forwards to Flagsmith."""
    connected = False
    try:
        async with (httpx2.AsyncClient(headers={"Authorization": f"Api-Key {org_api_key}"}, timeout=20) as http,
                    streamable_http_client(mcp_url, http_client=http) as (read, write),
                    ClientSession(read, write) as session):
            await session.initialize()
            connected = True
            yield Reader(session)
    except Exception as e:
        inner = e
        while isinstance(inner, BaseExceptionGroup) and inner.exceptions:  # the MCP client's task group wraps errors
            inner = inner.exceptions[0]
        # An error from the caller's own block is theirs, not a connection problem; pass it through unchanged.
        if connected or isinstance(inner, (FlagsmithRefused, FlagsmithUnavailable)):
            raise inner from None
        raise FlagsmithUnavailable("mcp", f"cannot reach the Flagsmith MCP server at {mcp_url} "
                                          f"({type(inner).__name__}: {inner})") from inner
