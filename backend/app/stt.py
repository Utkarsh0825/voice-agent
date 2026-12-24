"""Speech-to-text with whisper.cpp (`whisper-server`, large-v3-turbo q5) on 127.0.0.1:8179."""
from __future__ import annotations

import io
import re
import shutil
import socket
import subprocess
import threading
import time
import wave
from pathlib import Path

import httpx

from .llm import MODAL_APP, ROOT

MODELS = [ROOT / "models" / "whisper" / "ggml-large-v3-turbo-q5_0.bin",
          ROOT.parent / "SignalAi" / "models" / "whisper" / "ggml-base.en.bin"]
PORT = 8179


def is_repetition_loop(text: str) -> bool:
    """Reject filler phrases repeated by the decoder, while allowing ordinary repeated words."""
    words = re.findall(r"[\w]+(?:['’][\w]+)?", text.lower())
    for start in range(len(words)):
        for size in range(1, min(8, (len(words) - start) // 4) + 1):
            phrase = words[start:start + size]
            end = start + size
            while words[end:end + size] == phrase:
                end += size
            repeats = (end - start) // size
            if repeats >= 6 or (repeats >= 4 and end - start >= max(8, len(words) // 2)):
                return True
    return False


class STT:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()
        self.model = next((m for m in MODELS if m.exists()), None)
        self.bin = shutil.which("whisper-server") or "/opt/homebrew/bin/whisper-server"

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> None:
        with self.lock:
            if self.running or not self.model:
                return
            logfile = Path("/tmp/station-agent-whisper.log") if MODAL_APP else ROOT / "data" / "whisper.log"
            with logfile.open("wb") as log:
                self.proc = subprocess.Popen(
                    [self.bin, "-m", str(self.model), "--host", "127.0.0.1", "--port", str(PORT),
                     "-t", "4" if MODAL_APP else "6", "-l", "en"],
                    stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                )
            for _ in range(120):
                if self.proc.poll() is not None:
                    raise RuntimeError("whisper-server exited during startup")
                with socket.socket() as s:
                    s.settimeout(0.3)
                    if s.connect_ex(("127.0.0.1", PORT)) == 0:
                        return
                time.sleep(0.25)
            self.stop()
            raise RuntimeError("whisper-server did not become ready")

    def stop(self) -> None:
        if self.running:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def transcribe(self, wav: bytes) -> dict:
        self.start()
        t = time.perf_counter()
        params = {"response_format": "json", "temperature": "0.0"}
        if MODAL_APP:
            # Whisper audio context has 50 frames per second. Leave room at both ends of the utterance.
            with wave.open(io.BytesIO(wav)) as clip:
                seconds = clip.getnframes() / clip.getframerate()
            params["audio_ctx"] = str(min(1500, max(256, round(50 * (seconds + 3)))))
            params["temperature_inc"] = "0"
        r = httpx.post(f"http://127.0.0.1:{PORT}/inference", files={"file": ("a.wav", wav, "audio/wav")},
                       data=params, timeout=60, trust_env=False)
        r.raise_for_status()
        text = (r.json().get("text") or "").strip()
        text = "" if text.lower().strip(" .[]()") in ("blank_audio", "silence", "music", "") else text
        return {"text": text, "ms": round((time.perf_counter() - t) * 1000), "model": self.model.name if self.model else None}


STT_ENGINE = STT()
