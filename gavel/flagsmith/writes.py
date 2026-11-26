"""Writes through the Admin API. Flagsmith's MCP server has no tool for refresh or complete, so these go direct.

The whole write surface is two calls: refresh (results or exposures) and complete with a rollout decision."""

import httpx

from gavel.flagsmith.types import CompleteOutcome, FlagsmithRefused, FlagsmithUnavailable, RefreshOutcome

DEFAULT_RETRY_AFTER = 300.0


def experiment_path(env_key: str, experiment_id: int) -> str:
    return f"/api/v1/environments/{env_key}/experiments/{experiment_id}"


class Writer:
    def __init__(self, api_url: str, org_api_key: str):
        self.api_url = api_url.rstrip("/")
        self.headers = {"Authorization": f"Api-Key {org_api_key}"}

    async def _send(self, method: str, path: str, body: dict | None = None) -> httpx.Response:
        try:
            async with httpx.AsyncClient(base_url=self.api_url, headers=self.headers, timeout=20) as client:
                r = await client.request(method, path, json=body)
        except httpx.HTTPError as e:
            raise FlagsmithUnavailable("api", f"{method} {path}: {e}") from e
        if r.status_code >= 500:
            raise FlagsmithUnavailable("api", f"{method} {path} -> {r.status_code}")
        return r

    @staticmethod
    def _body(r: httpx.Response):
        try:
            return r.json()
        except ValueError:
            return r.text[:300]

    async def refresh(self, env_key: str, experiment_id: int, kind: str) -> RefreshOutcome:
        r = await self._send("POST", f"{experiment_path(env_key, experiment_id)}/{kind}/refresh/")
        if r.status_code in (200, 202):
            return RefreshOutcome("accepted", r.status_code)
        if r.status_code == 429:
            return RefreshOutcome("throttled", 429, float(r.headers.get("Retry-After") or DEFAULT_RETRY_AFTER))
        if r.status_code == 400 and "final" in str(self._body(r)).lower():
            return RefreshOutcome("final", 400)
        raise FlagsmithRefused(r.status_code, f"{kind} refresh: {self._body(r)}")

    async def complete(self, env_key: str, experiment_id: int, body: dict) -> CompleteOutcome:
        """Body is the rollout decision, required since Flagsmith 2.295. A 400 is not an error here: the caller
        checks the status, because a retried complete returns 400."""
        r = await self._send("POST", f"{experiment_path(env_key, experiment_id)}/complete/", body)
        if r.status_code == 200:
            return CompleteOutcome(200, True, self._body(r))
        if r.status_code == 400:
            return CompleteOutcome(400, False, self._body(r))
        raise FlagsmithRefused(r.status_code, f"complete: {self._body(r)}")

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                return (await client.get(f"{self.api_url}/health")).status_code == 200
        except httpx.HTTPError:
            return False
