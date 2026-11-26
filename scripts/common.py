"""Small helpers shared by the setup scripts: the .env file and a logged Admin API client."""

import shutil
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"


def read_env() -> dict[str, str]:
    if not ENV_FILE.exists():
        shutil.copy(ROOT / ".env.example", ENV_FILE)
    values = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def write_env(updates: dict[str, str]) -> None:
    """Rewrite only the given keys, keeping comments and order."""
    read_env()
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    seen = set()
    for i, line in enumerate(lines):
        key = line.partition("=")[0].strip()
        if key in updates and not line.lstrip().startswith("#"):
            lines[i] = f"{key}={updates[key]}"
            seen.add(key)
    lines += [f"{k}={v}" for k, v in updates.items() if k not in seen]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


class Admin:
    """Thin Admin API client that prints one line per call, so a reset is readable."""

    def __init__(self, base_url: str, auth: str, quiet: bool = False):
        self.client = httpx.Client(base_url=base_url.rstrip("/") + "/api/v1", timeout=30,
                                   headers={"Authorization": auth})
        self.quiet = quiet

    def call(self, method: str, path: str, body=None, ok=(200, 201, 202, 204)):
        r = self.client.request(method, path, json=body)
        if not self.quiet:
            print(f"  {method} /api/v1{path} -> {r.status_code}")
        if r.status_code not in ok:
            sys.exit(f"Flagsmith refused {method} {path}: {r.status_code} {r.text[:400]}")
        return r.json() if r.content else None


def wait_for_flagsmith(base_url: str, seconds: int = 180) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if httpx.get(f"{base_url}/health", timeout=3).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    sys.exit(f"Flagsmith did not answer at {base_url}/health. Is `docker compose up -d` running?")
