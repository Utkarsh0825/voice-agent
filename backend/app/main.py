"""Station Agent Trainer API (127.0.0.1:8100). Serves the built UI too."""
from __future__ import annotations

import asyncio
import collections
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import queue
import threading

import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response

from . import live, personas, session
from .haru import HARU, available as haru_available, build_card
from .llm import ENGINE, MODEL_INFO, installed
from .scenarios import SCENARIOS, fill, public
from .stt import STT_ENGINE
from .tts import TTS_ENGINE

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"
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
    for k in ("chat_model", "judge_model"):
        if session.SETTINGS[k] not in ids and ids:
            session.SETTINGS[k] = "Qwen3-4B-Instruct-2507-4bit" if "Qwen3-4B-Instruct-2507-4bit" in ids else sorted(ids)[0]
    # warm up in the background: models, voice, speech recognition, live feeds
    async def warm():
        await asyncio.to_thread(ENGINE.ensure, list({session.SETTINGS["chat_model"], session.SETTINGS["judge_model"]}))
        await asyncio.to_thread(TTS_ENGINE.synth, "Ready.", "af_heart", 1.0)
        await asyncio.to_thread(STT_ENGINE.start)
        await asyncio.to_thread(live.alerts)
    asyncio.create_task(warm())
    yield
    STT_ENGINE.stop()


app = FastAPI(title="Station Agent Trainer", lifespan=lifespan, docs_url="/api/docs")


async def _voice(text: str, voice: str, speed: float, gender: str) -> dict:
    if not session.SETTINGS["voice"] or not text:
        return {}
    wav, meta = await asyncio.to_thread(TTS_ENGINE.synth, text, voice, speed, gender)
    return {"audio": _store_audio(wav), "tts": meta}


# ---------------------------------------------------------------- meta & settings
@app.get("/api/meta")
def meta():
    return {"scenarios": [public(s) for s in SCENARIOS], "settings": session.SETTINGS, "models": installed(),
            "loaded": ENGINE.loaded(), "tts_engine": "kokoro" if TTS_ENGINE.error is None else "macos_say",
            "tts_error": TTS_ENGINE.error, "stt": {"running": STT_ENGINE.running, "model": STT_ENGINE.model.name if STT_ENGINE.model else None},
            "haru": haru_available(), "voices": personas.VOICES and sorted({v for vs in personas.VOICES.values() for v in vs}), "live": live.status()}


@app.patch("/api/settings")
async def patch_settings(body: dict):
    ids = {m["id"] for m in installed()}
    for k in ("chat_model", "judge_model"):
        if k in body and body[k] not in ids:
            raise HTTPException(400, f"Model not installed: {body[k]}")
    s = session.save_settings(body)
    if "chat_model" in body or "judge_model" in body:
        await asyncio.to_thread(ENGINE.ensure, list({s["chat_model"], s["judge_model"]}))
    return {"settings": s, "loaded": ENGINE.loaded()}


# ---------------------------------------------------------------- live data
@app.get("/api/live/summary")
def live_summary():
    al = live.alerts()
    return {"alerts": al[:40], "alert_count": len(al), "elevator_outages": len(live.elevator_outages()), "status": live.status()}


@app.get("/api/live/station/{key}")
def live_station(key: str):
    if key not in live.STATION_BY_KEY:
        raise HTTPException(404, "unknown station")
    return live.station_panel(key)


# ---------------------------------------------------------------- training session
def _panel(sess: dict) -> dict | None:
    key = sess["facts"].get("station_key")
    if key and live.STATION_BY_KEY[key]["name"].split("-")[0].lower() in sess["facts"].get("station", "").lower():
        return live.station_panel(key)
    return {"key": None, "name": sess["facts"].get("station"), "routes": [], "arrivals": [], "alerts": [],
            "elevator_outages": [], "updated": None, "live_ok": live.status()["ok"]}


@app.post("/api/session/start")
async def start(body: dict):
    await asyncio.to_thread(HARU.unload)
    try:
        sess, turn = await asyncio.to_thread(session.start, body.get("scenario_id"))
    except KeyError as e:
        raise HTTPException(404, "unknown scenario") from e
    p = sess["persona"]
    v = await _voice(turn["text"], p["voice"], p["speed"], p["gender"])
    return {"session_id": sess["id"], "scenario": public(sess["scenario"]), "persona": personas.public(p),
            "station": await asyncio.to_thread(_panel, sess), "live_used": sess["facts"].get("live_used"),
            "turn": turn | v, "max_questions": session.MAX_Q}


@app.post("/api/session/{sid}/reply")
async def reply(sid: str, body: dict):
    sess = session.SESSIONS.get(sid)
    if not sess:
        raise HTTPException(404, "session not found")
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "empty reply")
    try:
        turn = await asyncio.to_thread(session.agent_reply, sid, text)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    p = sess["persona"]
    v = await _voice(turn["text"], p["voice"], p["speed"], p["gender"])
    return {"turn": turn | v, "questions": sess["q_count"], "ended": sess["ended"]}


@app.post("/api/session/{sid}/end")
def end(sid: str):
    if sid not in session.SESSIONS:
        raise HTTPException(404, "session not found")
    session.end(sid)
    return {"ended": True}


@app.post("/api/session/{sid}/score")
async def score(sid: str):
    if sid not in session.SESSIONS:
        raise HTTPException(404, "session not found")
    session.end(sid)
    sess = session.SESSIONS[sid]
    res = await asyncio.to_thread(session.score, sid)
    return res | {"persona": personas.public(sess["persona"]) | {"background": sess["persona"]["background"]},
                  "situation": fill(sess["scenario"]["situation"], sess["facts"])}


@app.get("/api/history")
def history():
    return {"sessions": session.history()}


# ---------------------------------------------------------------- open chat (guardrails off)
@app.post("/api/open/start")
async def open_start():
    await asyncio.to_thread(HARU.unload)
    s = session.open_start()
    hello = f"Hey, I'm {session.SETTINGS['open_name']}. What's on your mind?"
    s["history"].append({"role": "assistant", "content": hello})
    return {"session_id": s["id"], "turn": {"role": "assistant", "text": hello} | await _voice(hello, session.SETTINGS["open_voice"], 1.0, "female")}


@app.post("/api/open/{sid}/reply")
async def open_reply(sid: str, body: dict):
    if sid not in session.SESSIONS:
        raise HTTPException(404, "session not found")
    turn = await asyncio.to_thread(session.open_reply, sid, (body.get("text") or "").strip())
    v = session.SETTINGS["open_voice"]
    return {"turn": turn | await _voice(turn["text"], v, 1.0, "male" if v[1] == "m" else "female")}


# ---------------------------------------------------------------- audio
@app.post("/api/stt")
async def stt(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) < 2000:
        return {"text": ""}
    return await asyncio.to_thread(STT_ENGINE.transcribe, data)


@app.get("/api/audio/{name}")
def audio(name: str):
    wav = AUDIO.get(name.removesuffix(".wav"))
    if wav is None:
        raise HTTPException(404, "expired")
    return Response(wav, media_type="audio/wav")


@app.post("/api/tts/preview")
async def tts_preview(body: dict):
    wav, meta = await asyncio.to_thread(TTS_ENGINE.synth, body.get("text", "Hi, this is my voice."), body.get("voice", "af_heart"),
                                        float(body.get("speed", 1.0)), "female")
    return Response(wav, media_type="audio/wav", headers={"X-TTS-Engine": meta["engine"]})


@app.get("/api/models")
def models():
    return {"installed": installed(), "loaded": ENGINE.loaded(), "info": MODEL_INFO, "stats": ENGINE.last_stats}


# ---------------------------------------------------------------- Haru full-duplex
@app.get("/api/haru/status")
def haru_status():
    return {"available": haru_available(), "loaded": HARU.model is not None, "active": HARU.active.is_set(),
            "last": HARU.last, "load_seconds": HARU.load_seconds}


@app.post("/api/haru/unload")
async def haru_unload():
    await asyncio.to_thread(HARU.unload)
    return {"loaded": HARU.model is not None}


@app.websocket("/api/haru/ws")
async def haru_ws(ws: WebSocket):
    """Client sends a JSON config, then raw float32 24 kHz mic audio (any chunk size).
    Server sends binary float32 audio frames (3200 samples) and JSON events (text, stats, status)."""
    await ws.accept()
    if not haru_available():
        await ws.send_json({"type": "error", "message": "Haru model not installed"})
        await ws.close()
        return
    if HARU.active.is_set():
        await ws.send_json({"type": "error", "message": "Another Haru call is active"})
        await ws.close()
        return
    cfg = await ws.receive_json()
    voice = cfg.get("voice") or session.SETTINGS["open_voice"]
    card, speak_first, info = build_card(cfg.get("persona", "companion"), cfg.get("name") or session.SETTINGS["open_name"],
                                         voice, cfg.get("user_name", ""))
    await ws.send_json({"type": "info", **info})
    loop = asyncio.get_running_loop()
    outq: asyncio.Queue = asyncio.Queue()
    inq: queue.Queue = queue.Queue()
    stop = threading.Event()
    fut = HARU.run(card, voice, speak_first, inq, lambda item: loop.call_soon_threadsafe(outq.put_nowait, item), stop)

    async def reader():
        try:
            while True:
                msg = await ws.receive()
                if msg.get("type") == "websocket.disconnect":
                    break
                if msg.get("bytes"):
                    inq.put(np.frombuffer(msg["bytes"], dtype=np.float32).copy())
                elif msg.get("text") and "stop" in msg["text"]:
                    break
        except (WebSocketDisconnect, RuntimeError):
            pass
        stop.set()

    async def writer():
        while not (stop.is_set() and outq.empty()):
            try:
                item = await asyncio.wait_for(outq.get(), timeout=0.5)
            except asyncio.TimeoutError:
                if fut.done():
                    break
                continue
            try:
                if isinstance(item, dict):
                    await ws.send_json(item)
                else:
                    await ws.send_bytes(item.audio.astype(np.float32).tobytes())
                    if item.text:
                        await ws.send_json({"type": "text", "text": item.text})
            except Exception:
                stop.set()
                break

    await asyncio.gather(reader(), writer())
    stop.set()
    await asyncio.wrap_future(fut)
    try:
        await ws.close()
    except Exception:
        pass


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "not found"}, 404)
    f = DIST / path
    if path and f.is_file():
        return FileResponse(f)
    if (DIST / "index.html").exists():
        return FileResponse(DIST / "index.html")
    return JSONResponse({"detail": "UI not built. Run scripts/start.sh"}, 404)
