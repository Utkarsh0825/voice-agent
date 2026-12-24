"""Station Agent Trainer API (127.0.0.1:8100). Serves the built UI too."""
from __future__ import annotations

import asyncio
import collections
import json
import logging
import uuid
from base64 import b64encode
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from . import live, personas, scenarios, session
from .llm import ENGINE, MODAL_APP, installed
from .stt import STT_ENGINE, is_repetition_loop
from .tts import TTS_ENGINE

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"
LOG = logging.getLogger(__name__)
AUDIO: collections.OrderedDict[str, bytes] = collections.OrderedDict()


def _store_audio(wav: bytes) -> str:
    aid = uuid.uuid4().hex[:12]
    AUDIO[aid] = wav
    while len(AUDIO) > 60:
        AUDIO.popitem(last=False)
    return f"/api/audio/{aid}.wav"


@asynccontextmanager
async def lifespan(app: FastAPI):
    ids = {m["id"] for m in installed()}
    if session.SETTINGS["model"] not in ids and ids:
        session.SETTINGS["model"] = sorted(ids)[-1]

    async def warm():   # load everything up front so the first customer answers instantly
        await asyncio.to_thread(ENGINE.ensure, [session.SETTINGS["model"]])
        await asyncio.to_thread(TTS_ENGINE.synth, "Ready.", "af_heart", 1.0)
        await asyncio.to_thread(STT_ENGINE.start)
        await asyncio.to_thread(live.alerts)
        await asyncio.to_thread(live.elevator_outages)
    asyncio.create_task(warm())
    yield
    STT_ENGINE.stop()


app = FastAPI(title="Station Agent Trainer", lifespan=lifespan, docs_url="/api/docs")


async def _voice(text: str, voice: str, speed: float, gender: str, *, inline: bool = False) -> dict:
    if not text:
        return {}
    wav, meta = await asyncio.to_thread(TTS_ENGINE.synth, text, voice, speed, gender)
    audio = f"data:audio/wav;base64,{b64encode(wav).decode('ascii')}" if inline else _store_audio(wav)
    return {"audio": audio, "tts": meta}


async def _say(sess: dict, turn: dict, *, inline: bool = False) -> dict:
    p = sess["persona"]
    return turn | await _voice(turn["text"], p["voice"], p["speed"] * session.SETTINGS["voice_speed"], p["gender"],
                               inline=inline)


def _need(sid: str) -> dict:
    sess = session.SESSIONS.get(sid)
    if not sess:
        raise HTTPException(404, "session not found")
    return sess


@app.get("/api/meta")
def meta():
    return {"scenarios": [scenarios.public(s) for s in scenarios.everything()], "settings": session.SETTINGS,
            "models": installed(), "runtime": "modal" if MODAL_APP else "local", "stt": {"running": STT_ENGINE.running}, "live": live.status()}


@app.patch("/api/settings")
async def patch_settings(body: dict):
    if "model" in body and body["model"] not in {m["id"] for m in installed()}:
        raise HTTPException(400, f"Model not installed: {body['model']}")
    s = session.save_settings(body)
    if "model" in body:
        await asyncio.to_thread(ENGINE.ensure, [s["model"]])
    return {"settings": s}


@app.post("/api/scenarios")
def save_scenario(body: dict):
    try:
        return scenarios.save_custom(body)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.delete("/api/scenarios/{sid}")
def delete_scenario(sid: str):
    scenarios.delete_custom(sid)
    return {"deleted": sid}


@app.get("/api/live/summary")
def live_summary():
    al = live.alerts()
    return {"alert_count": len(al), "elevator_outages": len(live.elevator_outages()), "status": live.status()}


@app.get("/api/live/station/{key}")
def live_station(key: str):
    if key not in live.STATION_BY_KEY:
        raise HTTPException(404, "unknown station")
    return live.station_panel(key)


def _panel(sess: dict) -> dict:
    key = sess["facts"].get("station_key")
    if key and live.STATION_BY_KEY[key]["name"].split("-")[0].lower() in sess["facts"].get("station", "").lower():
        return live.station_panel(key)
    return {"key": None, "name": sess["facts"].get("station"), "routes": [], "arrivals": [], "alerts": [],
            "elevator_outages": [], "updated": None, "live_ok": live.status()["ok"]}


@app.post("/api/session/start")
async def start(body: dict):
    try:
        sess, turn = await asyncio.to_thread(session.start, body.get("scenario_id"))
    except KeyError as e:
        raise HTTPException(404, "unknown scenario") from e
    async def prepare_model() -> None:
        if MODAL_APP:
            try:
                await asyncio.to_thread(ENGINE.prewarm, session.SETTINGS["model"])
            except Exception as error:
                LOG.exception("Modal model failed to become ready")
                raise HTTPException(503, "The model could not start. Please try again.") from error

    station, opening, _ = await asyncio.gather(
        asyncio.to_thread(_panel, sess), _say(sess, turn), prepare_model(),
    )
    return {"session_id": sess["id"], "scenario": scenarios.public(sess["scenario"]), "persona": personas.public(sess["persona"]),
            "station": station, "live_used": sess["facts"].get("live_used"),
            "turn": opening, "steps": session.steps(sess)}


async def _reply(sid: str, sess: dict, text: str, *, inline: bool = False) -> dict:
    try:
        turn = await asyncio.to_thread(session.agent_reply, sid, text)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return {"turn": await _say(sess, turn, inline=inline), "steps": session.steps(sess)}


@app.post("/api/session/{sid}/reply")
async def reply(sid: str, body: dict):
    sess = _need(sid)
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "empty reply")
    return await _reply(sid, sess, text)


@app.post("/api/session/{sid}/voice-reply")
async def voice_reply(sid: str, request: Request, file: UploadFile = File(...)):
    sess = _need(sid)
    if sess["ended"]:
        raise HTTPException(409, "Conversation already ended")
    result = await _transcribe(await file.read())
    text = result["text"].strip()
    if "application/x-ndjson" not in request.headers.get("accept", ""):
        if not text:
            return {"text": "", "turn": None, "stt": result}
        return {"text": text, "stt": result} | await _reply(sid, sess, text, inline=True)

    async def events():
        yield json.dumps({"type": "transcript", "text": text, "retry": result.get("retry", False)}) + "\n"
        if not text:
            return
        try:
            reply = await _reply(sid, sess, text, inline=True)
            yield json.dumps({"type": "reply"} | reply) + "\n"
        except HTTPException as error:
            yield json.dumps({"type": "error", "detail": error.detail}) + "\n"
        except Exception:
            LOG.exception("Voice reply failed after transcription")
            yield json.dumps({"type": "error", "detail": "The customer could not reply. Please try again."}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


@app.post("/api/session/{sid}/review")
async def review(sid: str):
    _need(sid)
    return await asyncio.to_thread(session.review, sid)


async def _transcribe(data: bytes) -> dict:
    if len(data) < 2000:
        return {"text": ""}
    try:
        result = await asyncio.to_thread(ENGINE.transcribe if MODAL_APP else STT_ENGINE.transcribe, data)
    except Exception:
        if not MODAL_APP:
            raise
        LOG.exception("CUDA transcription failed; trying CPU Whisper")
        result = await asyncio.to_thread(STT_ENGINE.transcribe, data)
    if MODAL_APP and is_repetition_loop(result["text"]):
        return result | {"text": "", "retry": True}
    return result


@app.post("/api/stt")
async def stt(file: UploadFile = File(...)):
    return await _transcribe(await file.read())


@app.get("/api/audio/{name}")
def audio(name: str):
    wav = AUDIO.get(name.removesuffix(".wav"))
    if wav is None:
        raise HTTPException(404, "expired")
    return Response(wav, media_type="audio/wav")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "not found"}, 404)
    f = (DIST / path).resolve()
    if path and f.is_relative_to(DIST) and f.is_file():
        return FileResponse(f)
    if (DIST / "index.html").exists():
        return FileResponse(DIST / "index.html")
    return JSONResponse({"detail": "UI not built. Run scripts/start.sh"}, 404)
