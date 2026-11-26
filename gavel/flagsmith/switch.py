"""GAVEL's own off switch: the flag gavel_actions_enabled in a separate Flagsmith environment, "gavel control".

The executor reads it before every step and the approve endpoint reads it before accepting an approval. It fails
closed: no control environment configured, Flagsmith unreachable, the flag missing, or the flag off all mean off.
It is read fresh every time, so turning it off in the Flagsmith dashboard stops a run at its next step.
"""

from dataclasses import dataclass

import httpx

from gavel import times

FLAG = "gavel_actions_enabled"
SOURCE = "flagsmith:/api/v1/flags/ (environment gavel control)"


@dataclass(frozen=True)
class ActionsState:
    enabled: bool
    detail: str
    read_at: str
    source: str = SOURCE

    def as_dict(self) -> dict:
        return {"flag": FLAG, "enabled": self.enabled, "detail": self.detail, "read_at": self.read_at,
                "source": self.source}


def read(settings) -> ActionsState:
    now = times.iso(times.now())
    if not settings.control_env_key:
        return ActionsState(False, "no control environment configured (FLAGSMITH_CONTROL_ENV_KEY is empty)", now)
    try:
        r = httpx.get(f"{settings.api_url}/api/v1/flags/", headers={"X-Environment-Key": settings.control_env_key},
                      timeout=3)
    except httpx.HTTPError as e:
        return ActionsState(False, f"could not read {FLAG}: {type(e).__name__}", now)
    if r.status_code != 200:
        return ActionsState(False, f"could not read {FLAG}: HTTP {r.status_code}", now)
    flag = next((f for f in r.json() if f.get("feature", {}).get("name") == FLAG), None)
    if flag is None:
        return ActionsState(False, f"{FLAG} does not exist in the control environment", now)
    if flag.get("enabled") is True:
        return ActionsState(True, f"{FLAG} is on", now)
    return ActionsState(False, f"{FLAG} is off", now)
