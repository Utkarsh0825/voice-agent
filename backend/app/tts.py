"""Neural TTS with Kokoro-82M (mlx-audio) — many American/British male & female voices, speed per mood.
Falls back to macOS `say` if Kokoro is unavailable. Runs on the shared MLX thread."""
from __future__ import annotations

import io
import re
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from .llm import EXEC, MODAL_APP, ROOT
from .speakable import speakable

KOKORO = ROOT / "models" / "tts" / "Kokoro-82M-bf16"
SAY_FALLBACK = {"female": "Samantha", "male": "Alex"}


class TTS:
    def __init__(self) -> None:
        self.model = None
        self.pipelines = {}
        self.error: str | None = None
        self.engine = "kokoro"

    def _load(self):
        if self.model is None:
            from mlx_audio.tts.utils import load_model
            self.model = load_model(str(KOKORO))
        return self.model

    def _kokoro(self, text: str, voice: str, speed: float) -> bytes:
        lang = "b" if voice.startswith("b") else "a"
        sr = 24000
        if MODAL_APP:
            from kokoro import KModel, KPipeline

            repo = "hexgrad/Kokoro-82M"
            if self.model is None:
                self.model = KModel(repo_id=repo).eval()
            if lang not in self.pipelines:
                self.pipelines[lang] = KPipeline(lang_code=lang, repo_id=repo, model=self.model, device="cpu")
            chunks = [np.asarray(audio, dtype=np.float32).reshape(-1)
                      for _, _, audio in self.pipelines[lang](text, voice=voice, speed=speed)]
        else:
            chunks = []
            for res in self._load().generate(text=text, voice=voice, speed=speed, lang_code=lang, verbose=False):
                chunks.append(np.asarray(res.audio, dtype=np.float32).reshape(-1))
                sr = getattr(res, "sample_rate", sr)
        audio = np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.float32)
        buf = io.BytesIO()
        sf.write(buf, audio, sr, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def _say(self, text: str, gender: str, speed: float) -> bytes:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "o.wav"
            rate = str(int(185 * speed))
            subprocess.run(["say", "-v", SAY_FALLBACK.get(gender, "Samantha"), "-r", rate, "-o", str(out),
                            "--file-format=WAVE", "--data-format=LEI16@22050", text], check=True, capture_output=True)
            return out.read_bytes()

    def synth(self, text: str, voice: str, speed: float = 1.0, gender: str = "female") -> tuple[bytes, dict]:
        text = speakable(re.sub(r"\s+", " ", text).strip())   # 911 → "nine one one", OMNY → "O M N Y", 42 St → 42nd Street
        t = time.perf_counter()
        if MODAL_APP:
            wav = EXEC.submit(self._kokoro, text, voice, speed).result()
            return wav, {"engine": "kokoro", "voice": voice, "ms": round((time.perf_counter() - t) * 1000)}
        if self.error is None:
            try:
                wav = EXEC.submit(self._kokoro, text, voice, speed).result()
                return wav, {"engine": "kokoro", "voice": voice, "ms": round((time.perf_counter() - t) * 1000)}
            except Exception as e:
                self.error = f"{type(e).__name__}: {e}"[:300]
        wav = self._say(text, gender, speed)
        return wav, {"engine": "macos_say", "voice": SAY_FALLBACK.get(gender), "ms": round((time.perf_counter() - t) * 1000),
                     "note": self.error}


TTS_ENGINE = TTS()
