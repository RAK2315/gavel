"""Turn GAVEL's actions on or off in Flagsmith, the same as toggling gavel_actions_enabled in the dashboard.

Usage: uv run python scripts/actions_switch.py on|off
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common import Admin, read_env  # noqa: E402

from gavel.flagsmith.switch import FLAG  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in ("on", "off"):
        sys.exit("usage: actions_switch.py on|off")
    env = read_env()
    admin = Admin(env["FLAGSMITH_API_URL"], auth=f"Api-Key {env['FLAGSMITH_ORG_API_KEY']}")
    control = env["FLAGSMITH_CONTROL_ENV_KEY"]
    feature = next(f for f in admin.call("GET", f"/projects/{env['FLAGSMITH_PROJECT_ID']}/features/?page_size=100")["results"]
                   if f["name"] == FLAG)
    fs = admin.call("GET", f"/environments/{control}/featurestates/?feature={feature['id']}")["results"][0]
    admin.call("PATCH", f"/environments/{control}/featurestates/{fs['id']}/", {"enabled": sys.argv[1] == "on"})
    print(f"{FLAG} is now {sys.argv[1]} in the control environment")


if __name__ == "__main__":
    main()
