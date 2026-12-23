"""Speech-to-text with whisper.cpp (`whisper-server`, large-v3-turbo q5) on 127.0.0.1:8179."""
from __future__ import annotations

import shutil
import socket
import subprocess
import time

import httpx

from .llm import ROOT

MODELS = [ROOT / "models" / "whisper" / "ggml-large-v3-turbo-q5_0.bin",
          ROOT.parent / "SignalAi" / "models" / "whisper" / "ggml-base.en.bin"]
PORT = 8179


class STT:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.model = next((m for m in MODELS if m.exists()), None)
        self.bin = shutil.which("whisper-server") or "/opt/homebrew/bin/whisper-server"

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> None:
        if self.running or not self.model:
            return
        log = open(ROOT / "data" / "whisper.log", "wb")
        self.proc = subprocess.Popen([self.bin, "-m", str(self.model), "--host", "127.0.0.1", "--port", str(PORT),
                                      "-t", "6", "-l", "en"], stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        for _ in range(120):
            with socket.socket() as s:
                s.settimeout(0.3)
                if s.connect_ex(("127.0.0.1", PORT)) == 0:
                    return
            time.sleep(0.25)

    def stop(self) -> None:
        if self.running:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def transcribe(self, wav: bytes) -> dict:
        if not self.running:
            self.start()
        t = time.perf_counter()
        r = httpx.post(f"http://127.0.0.1:{PORT}/inference", files={"file": ("a.wav", wav, "audio/wav")},
                       data={"response_format": "json", "temperature": "0.0"}, timeout=60)
        r.raise_for_status()
        text = (r.json().get("text") or "").strip()
        text = "" if text.lower().strip(" .[]()") in ("blank_audio", "silence", "music", "") else text
        return {"text": text, "ms": round((time.perf_counter() - t) * 1000), "model": self.model.name if self.model else None}


STT_ENGINE = STT()
