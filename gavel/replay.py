"""Judge replay: the console running on recorded gavel-api responses, with no Flagsmith, Docker or keys.

Every response was captured from a live run by scripts/record_replay.py, so the numbers are Flagsmith's real ones from
that moment. The top bar says "Replay of a recorded run: not live" the whole time. Approve shows the recorded outcome
of the real approval ("after" frame); nothing else can change, and nothing is sent anywhere.

Run: uv run uvicorn gavel.replay:app --port 8010   (then open http://127.0.0.1:8010)
"""

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from gavel.config import ROOT

FRAMES = ROOT / "evidence" / "replay"
UI_DIST = ROOT / "ui" / "dist"
NOTE = ("Every number here is a real Flagsmith response recorded from a live GAVEL run. Nothing talks to Flagsmith; "
        "Approve shows what the real approval did.")

frames = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in FRAMES.glob("*.json")}
state = {"frame": "before"}
app = FastAPI(title="GAVEL replay")


def _refused(message: str) -> JSONResponse:
    return JSONResponse(status_code=409, content={"error": {"code": "replay", "message": message}})


@app.post("/api/proposals/{proposal_id}/approve", status_code=202)
async def approve(proposal_id: int):
    if "after" not in frames:
        return _refused("This replay has no recorded outcome.")
    state["frame"] = "after"
    return {"execution": "started", "replay": True}


@app.post("/api/replay/restart")
async def restart():
    state["frame"] = "before"
    return {"frame": "before"}


@app.post("/api/{path:path}")
async def refuse_writes(path: str):
    return _refused("This is a replay of a recorded run; nothing can change here.")


@app.get("/api/{path:path}")
async def recorded(path: str):
    frame = frames.get(state["frame"]) or next(iter(frames.values()), None)
    if frame is None:
        return JSONResponse(status_code=503, content={"error": {"code": "replay", "message": "no recorded frames"}})
    body = frame["responses"].get(f"/{path}")
    if body is None:
        body = frames.get("before", frame)["responses"].get(f"/{path}")
    if body is None:
        return JSONResponse(status_code=404, content={"error": {"code": "replay", "message": f"/{path} was not recorded"}})
    if path == "health":
        body = {**body, "replay": {"recorded_at": frame["recorded_at"], "note": NOTE}}
    return body


if UI_DIST.exists():
    app.mount("/assets", StaticFiles(directory=UI_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    async def spa(path: str):
        f = (UI_DIST / path).resolve()
        inside = f.is_relative_to(UI_DIST.resolve())
        return FileResponse(f if path and inside and f.is_file() and Path(path).suffix else UI_DIST / "index.html")
