"""Settings come from .env, re-read on every call so a demo reset is picked up without a restart."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    api_url: str
    mcp_url: str
    org_api_key: str
    project_id: str
    env_key: str
    control_env_key: str
    demo_app_path: Path
    demo_app_remote: str
    db_path: Path
    tick_seconds: float
    crash_after: str
    github_approvers: tuple[str, ...] = ()


def load() -> Settings:
    prefixes = ("FLAGSMITH_", "GAVEL_", "DEMO_")
    values = {**dotenv_values(ROOT / ".env"), **{k: v for k, v in os.environ.items() if k.startswith(prefixes)}}

    def get(key: str, default: str = "") -> str:
        return (values.get(key) or default).strip()

    def path(key: str, default: str) -> Path:
        p = Path(get(key, default))
        return p if p.is_absolute() else ROOT / p

    return Settings(
        api_url=get("FLAGSMITH_API_URL", "http://127.0.0.1:8000").rstrip("/"),
        mcp_url=get("FLAGSMITH_MCP_URL", "http://127.0.0.1:8002/mcp"),
        org_api_key=get("FLAGSMITH_ORG_API_KEY"),
        project_id=get("FLAGSMITH_PROJECT_ID"),
        env_key=get("FLAGSMITH_ENV_KEY"),
        control_env_key=get("FLAGSMITH_CONTROL_ENV_KEY"),
        demo_app_path=path("DEMO_APP_PATH", "data/demo-app"),
        demo_app_remote=get("DEMO_APP_REMOTE"),
        db_path=path("GAVEL_DB_PATH", "data/gavel.db"),
        tick_seconds=float(get("GAVEL_TICK_SECONDS", "5")),
        crash_after=get("GAVEL_CRASH_AFTER"),
        github_approvers=tuple(a.strip().lstrip("@").lower() for a in get("GAVEL_GITHUB_APPROVERS").split(",")
                               if a.strip()),
    )
