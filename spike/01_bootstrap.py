"""Create admin user, org, project, environment, and an Organisation API key."""
from fs import call, load, save

s = load()
EMAIL, PW = "spike@example.com", "Spike-Pass-12345!"

u = call("POST", "/auth/users/", body={"email": EMAIL, "password": PW, "re_password": PW,
                                        "first_name": "Spike", "last_name": "Admin"}, ok=(200, 201, 400))
tok = call("POST", "/auth/login/", body={"email": EMAIL, "password": PW})["key"]
s["token"] = tok
T = f"Token {tok}"

orgs = call("GET", "/organisations/", auth=T)
org = orgs["results"][0] if orgs.get("results") else call("POST", "/organisations/", auth=T, body={"name": "gavel-spike"})
s["org_id"] = org["id"]

proj = call("POST", "/projects/", auth=T, body={"name": "spike", "organisation": org["id"]})
s["project_id"] = proj["id"]
env = call("POST", "/environments/", auth=T, body={"name": "dev", "project": proj["id"]})
s["env_key"] = env["api_key"]
s["env_id"] = env["id"]

key = call("POST", f"/organisations/{org['id']}/master-api-keys/", auth=T, body={"name": "spike-agent"})
s["org_api_key"] = key["key"]
save(s)
print({k: v for k, v in s.items() if k not in ("token", "org_api_key")})
