"""One-time setup: admin user, organisation, project and an Organisation API key, written to .env.

Safe to re-run. The Organisation API key is created only if the one in .env no longer works.
"""

import httpx
from common import Admin, read_env, wait_for_flagsmith, write_env


def user_token(api: str, email: str, password: str) -> str:
    anon = Admin(api, auth="")
    anon.call("POST", "/auth/users/", {"email": email, "password": password, "re_password": password,
                                       "first_name": "Gavel", "last_name": "Admin"}, ok=(200, 201, 400))
    return anon.call("POST", "/auth/login/", {"email": email, "password": password})["key"]


def main() -> None:
    env = read_env()
    api = env["FLAGSMITH_API_URL"]
    wait_for_flagsmith(api)
    print("Bootstrapping Flagsmith at", api)

    user = Admin(api, auth=f"Token {user_token(api, env['FLAGSMITH_ADMIN_EMAIL'], env['FLAGSMITH_ADMIN_PASSWORD'])}")
    orgs = user.call("GET", "/organisations/")["results"]
    org = orgs[0] if orgs else user.call("POST", "/organisations/", {"name": "gavel"})

    projects = user.call("GET", f"/projects/?organisation={org['id']}")
    project = next((p for p in projects if p["name"] == "gavel"), None) or (projects[0] if projects else None)
    if project is None:
        project = user.call("POST", "/projects/", {"name": "gavel", "organisation": org["id"]})

    key = env.get("FLAGSMITH_ORG_API_KEY", "")
    if not key or httpx.get(f"{api}/api/v1/projects/", headers={"Authorization": f"Api-Key {key}"}).status_code != 200:
        key = user.call("POST", f"/organisations/{org['id']}/master-api-keys/", {"name": "gavel-agent"})["key"]
        print("  created a new Organisation API key")

    write_env({"FLAGSMITH_ORG_API_KEY": key, "FLAGSMITH_PROJECT_ID": str(project["id"])})
    print(f"Ready: organisation {org['id']}, project {project['id']} ({project['name']}). Keys are in .env.")


if __name__ == "__main__":
    main()
