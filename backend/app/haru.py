"""Haru-4B (higurashi-ai) full-duplex speech-to-speech, 8-bit MLX build (nano16/Haru-4B-mlx-8bit).

One 133 ms frame of your microphone audio in → one 133 ms frame of Haru's voice (+ text) out, continuously,
so you can interrupt and talk over each other like a phone call. Runs on the shared MLX thread; the chat
LLMs are unloaded while a Haru call is active to keep memory safe on 16 GB (measured peak ≈ 6.8 GB).

Haru is a base dialogue model: it follows a character card loosely and does not follow instructions, so it
is used for open conversation and for unscored "live customer" practice — never for scored training.
"""
from __future__ import annotations

import io
import json
import queue
import sys
import threading
import time

import numpy as np
import soundfile as sf

from .llm import ENGINE, EXEC, ROOT

MODEL_DIR = ROOT / "models" / "haru" / "Haru-4B-mlx-8bit"
VOICE_DIR = ROOT / "models" / "haru" / "voices"
FRAME = 3200
# Neutral reference line: Haru copies the VOICE of this clip; keep the words generic so it doesn't parrot them.
REF_TEXT = ("Yeah, I think that sounds about right. Let me see, it was probably around three or four o'clock, "
            "and honestly, it was a pretty normal day.")


def available() -> bool:
    return (MODEL_DIR / "model.safetensors").exists()


class Haru:
    def __init__(self) -> None:
        self.model = None
        self.load_seconds = None
        self.active = threading.Event()
        self.last = {}

    # ---- everything below runs on the MLX thread
    def _load(self):
        if self.model is None:
            ENGINE._unload_others(set())          # free the chat models first
            sys.path.insert(0, str(MODEL_DIR))
            from load_haru_8bit import load
            t = time.time()
            self.model = load(str(MODEL_DIR))
            self.load_seconds = round(time.time() - t, 1)
        return self.model

    def _unload(self):
        if self.model is not None:
            self.model = None
            import gc

            import mlx.core as mx
            gc.collect()
            mx.clear_cache()

    def _reference(self, voice: str) -> np.ndarray:
        VOICE_DIR.mkdir(parents=True, exist_ok=True)
        path = VOICE_DIR / f"{voice}.wav"
        if not path.exists():
            from .tts import TTS_ENGINE
            wav = TTS_ENGINE._kokoro(REF_TEXT, voice, 1.0)   # already on the MLX thread
            a, sr = sf.read(io.BytesIO(wav), dtype="float32")
            sf.write(path, a, sr)
        a, _ = sf.read(path, dtype="float32")
        return a

    def _call(self, card: dict, voice: str, speak_first: bool, inq: queue.Queue, emit, stop: threading.Event):
        from haru_mlx import DuplexConfig, DuplexSession
        from haru_mlx.prompt import card_templates, render_card

        self.active.set()
        try:
            emit({"type": "status", "message": "Loading Haru…"})
            model = self._load()
            prompt = render_card(card, card_templates()["templates"]["en"])
            sess = DuplexSession(model, system_prompt=prompt, reference=self._reference(voice),
                                 config=DuplexConfig(speak_first=speak_first, eop_bias=0.5 if speak_first else 0.0))
            emit({"type": "status", "message": "Connecting…"})
            f = sess.start()
            emit({"type": "ready", "load_seconds": self.load_seconds})
            emit(f)
            buf = np.zeros(0, dtype=np.float32)
            times, dropped = [], 0
            while not stop.is_set():
                try:
                    chunk = inq.get(timeout=0.3)
                except queue.Empty:
                    continue
                buf = np.concatenate([buf, chunk])
                while not inq.empty():                       # drain everything that arrived
                    buf = np.concatenate([buf, inq.get_nowait()])
                if len(buf) > FRAME * 5:                     # fell behind: drop old audio, keep latency low
                    keep = FRAME * 2 + len(buf) % FRAME
                    dropped += (len(buf) - keep) // FRAME
                    buf = buf[-keep:]
                while len(buf) >= FRAME and not stop.is_set():
                    f = sess.step(buf[:FRAME])
                    buf = buf[FRAME:]
                    times.append(f.seconds * 1000)
                    emit(f)
                    if len(times) % 15 == 0:
                        recent = times[-75:]
                        self.last = {"ms_per_frame": round(float(np.median(recent)), 1), "dropped_frames": dropped,
                                     "frames": len(times)}
                        emit({"type": "stats", **self.last})
        except Exception as e:  # surfaced to the UI
            emit({"type": "error", "message": f"{type(e).__name__}: {e}"})
        finally:
            self.active.clear()

    # ---- public
    def run(self, card, voice, speak_first, inq, emit, stop):
        return EXEC.submit(self._call, card, voice, speak_first, inq, emit, stop)

    def unload(self):
        if self.model is not None and not self.active.is_set():
            EXEC.submit(self._unload).result()


HARU = Haru()


def build_card(kind: str, name: str, voice: str, user_name: str = "") -> tuple[dict, bool, dict]:
    """Character card for a call. Returns (card, speak_first, info for the UI)."""
    gender = "male" if voice[1:2] == "m" else "female"
    if kind == "haru":
        base = json.loads((ROOT / "vendor/Haru/haru_mlx/haru_mlx/assets/cards/en.json").read_text())["chat"]
        return {**base, "gender": gender, "other_name": user_name}, False, {"title": "Haru", "subtitle": "The model's own persona"}
    if kind == "customer":
        import random

        from . import live, personas
        from .scenarios import SCENARIOS, fill
        sc = random.choice(SCENARIOS)
        p = personas.make(sc)
        p["gender"] = gender
        facts = live.bind(sc)
        persona = (f"{p['first']} is {p['age']}, {p['background']}. Right now {p['first']} is {p['mood_text']}. "
                   f"Talks like a real New Yorker: {p['style']}. Only cares about solving this subway problem.")
        situation = (f"{p['first']} walks up to the station booth at {facts.get('station', 'the station')} and talks to the "
                     f"Station Agent. The problem: {fill(sc['situation'], facts)} What {p['first']} wants: {sc['goal']} "
                     f"{p['first']} speaks first, explains the problem briefly, answers the agent's questions, and says "
                     "thank you once helped. Never talks about anything except this subway problem.")
        card = {"persona": persona, "name": p["first"], "gender": gender, "backchannel": "mid", "other_name": "",
                "relationship": "The other person is the MTA Station Agent at the booth. They have never met.",
                "situation": situation}
        return card, True, {"title": f"{p['name']} · {sc['title']}", "subtitle": f"{p['age']} · {p['mood'].replace('_', ' ')} · "
                            f"practice only (not scored)", "scenario": sc["title"], "situation": fill(sc["situation"], facts)}
    persona = (f"{name} is a warm, witty New Yorker in their late twenties who loves this city, good food, music and "
               "a good debate. Quick, natural and funny; asks questions back; honest when unsure.")
    card = {"persona": persona, "name": name, "gender": gender, "backchannel": "mid", "other_name": user_name,
            "relationship": "Friends who enjoy chatting.", "situation": "A relaxed voice call about anything at all."}
    return card, True, {"title": name, "subtitle": "Live full-duplex conversation"}
