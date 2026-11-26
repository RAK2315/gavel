"""Throwaway spike helpers. Not project code."""
import json
import os
import sys

import requests

BASE = "http://127.0.0.1:8000/api/v1"
STATE = os.path.join(os.path.dirname(__file__), "state.json")


def load():
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return {}


def save(s):
    with open(STATE, "w") as f:
        json.dump(s, f, indent=2)


def call(method, path, auth=None, body=None, ok=(200, 201, 202, 204), quiet=False):
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = auth
    r = requests.request(method, BASE + path, headers=headers, data=json.dumps(body) if body is not None else None)
    try:
        data = r.json()
    except ValueError:
        data = r.text[:300]
    if not quiet:
        print(f"{method} {path} -> {r.status_code}")
    if r.status_code not in ok:
        print(json.dumps(data, indent=2)[:2000] if not isinstance(data, str) else data)
        sys.exit(1)
    return data
