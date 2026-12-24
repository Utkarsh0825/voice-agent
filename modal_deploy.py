"""Deploy the existing trainer UI on CPU and its models on a scale-to-zero CUDA worker."""
from __future__ import annotations

import os
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent
APP_NAME = "station-agent-trainer"
GPU = os.environ.get("STATION_AGENT_GPU", "L4").upper()
if GPU not in {"L4", "T4"}:
    raise ValueError("STATION_AGENT_GPU must be L4 or T4")

GGUF = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
LLAMA_GGUF = "Llama-3.2-3B-Instruct-Q4_K_M.gguf"
MODELS = {"Qwen3-4B-Instruct-2507-4bit": GGUF, "Llama-3.2-3B-Instruct-4bit": LLAMA_GGUF}
WHISPER = "ggml-large-v3-turbo-q5_0.bin"
CUDA_WHISPER_DIR = "/weights/whisper-large-v3-turbo"


def download_qwen():
    from huggingface_hub import hf_hub_download

    hf_hub_download(
        "lmstudio-community/Qwen3-4B-Instruct-2507-GGUF", GGUF,
        revision="4edb920b6f14e3b9284d4502a6485103d72cde05", local_dir="/weights",
    )


def download_llama():
    from huggingface_hub import hf_hub_download

    hf_hub_download(
        "bartowski/Llama-3.2-3B-Instruct-GGUF", LLAMA_GGUF,
        revision="5ab33fa94d1d04e903623ae72c95d1696f09f9e8", local_dir="/weights",
    )


def download_cuda_whisper():
    from huggingface_hub import snapshot_download

    snapshot_download(
        "mobiuslabsgmbh/faster-whisper-large-v3-turbo", revision="0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
        allow_patterns=["model.bin", "*.json"], local_dir=CUDA_WHISPER_DIR,
    )


def download_voice_models():
    from huggingface_hub import hf_hub_download, snapshot_download

    hf_hub_download(
        "ggerganov/whisper.cpp", WHISPER,
        revision="5359861c739e955e79d9a303bcbc70fb988958b1", local_dir="/trainer/models/whisper",
    )
    kokoro = Path(snapshot_download(
        "hexgrad/Kokoro-82M", revision="f3ff3571791e39611d31c381e3a41a3af07b4987",
        allow_patterns=["config.json", "kokoro-v1_0.pth", "voices/a*.pt", "voices/b*.pt"],
    ))
    refs = kokoro.parents[1] / "refs"
    refs.mkdir(exist_ok=True)
    (refs / "main").write_text(kokoro.name)


gpu_image = (
    modal.Image.from_registry(
        "ghcr.io/ggml-org/llama.cpp@sha256:546e763c59946cd17f226e99fcc672fca59b89bf28ea05455985bf2d8d4fb4eb",
        add_python="3.11",
    )
    .entrypoint([])
    .pip_install("huggingface-hub==0.34.4", "httpx==0.28.1")
    .run_function(download_qwen, timeout=900)
    .run_function(download_llama, timeout=900)
    .pip_install("faster-whisper==1.2.1", "ctranslate2==4.6.2", "nvidia-cudnn-cu12==9.8.0.87")
    .run_function(download_cuda_whisper, timeout=900)
    .env({
        "STATION_AGENT_GPU": GPU,
        "LD_LIBRARY_PATH": "/usr/local/lib/python3.11/site-packages/nvidia/cudnn/lib:"
        "/usr/local/lib/python3.11/site-packages/nvidia/cublas/lib:"
        "/usr/local/cuda/lib64:/usr/local/nvidia/lib:/usr/local/nvidia/lib64:/app",
    })
)

web_image = (
    modal.Image.from_registry("node:22-bookworm-slim", add_python="3.11")
    .apt_install("build-essential", "cmake", "git", "espeak-ng", "libsndfile1")
    .run_commands(
        "git clone --depth 1 --branch v1.8.3 https://github.com/ggml-org/whisper.cpp /tmp/whisper"
        " && cmake -S /tmp/whisper -B /tmp/whisper/build -DGGML_NATIVE=OFF -DGGML_AVX=ON -DGGML_AVX2=ON"
        " -DGGML_FMA=ON -DGGML_F16C=ON -DBUILD_SHARED_LIBS=OFF"
        " && cmake --build /tmp/whisper/build --target whisper-server -j 4"
        " && install /tmp/whisper/build/bin/whisper-server /usr/local/bin/whisper-server"
        " && rm -rf /tmp/whisper",
    )
    .pip_install("torch==2.8.0+cpu", extra_index_url="https://download.pytorch.org/whl/cpu")
    .pip_install(
        "fastapi==0.116.1", "gtfs-realtime-bindings==3.0.0", "httpx==0.28.1",
        "huggingface-hub==0.34.4", "kokoro==0.9.4", "numpy==2.2.6",
        "python-multipart==0.0.22", "soundfile==0.13.1", "transformers==4.55.4",
        "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/"
        "en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl",
    )
    .env({"HF_HOME": "/weights/hf", "HF_HUB_DISABLE_TELEMETRY": "1"})
    .run_function(download_voice_models, timeout=900)
    .env({
        "STATION_AGENT_STATE": "/state",
        "STATION_AGENT_MODAL": APP_NAME,
        "HF_HUB_OFFLINE": "1",
        "OMP_NUM_THREADS": "2",
        "PYTHONPATH": "/trainer/backend",
    })
    .add_local_file(ROOT / "frontend/package.json", "/trainer/frontend/package.json", copy=True)
    .add_local_file(ROOT / "frontend/package-lock.json", "/trainer/frontend/package-lock.json", copy=True)
    .workdir("/trainer/frontend")
    .run_commands("npm ci --no-audit --no-fund")
    .add_local_dir(
        ROOT / "frontend", "/trainer/frontend", copy=True,
        ignore=["node_modules", "dist", "*.tsbuildinfo", ".DS_Store"],
    )
    .run_commands("npm run build && rm -rf node_modules")
    .add_local_dir(ROOT / "backend/app", "/trainer/backend/app", ignore=["__pycache__", "*.pyc"])
    .add_local_file(ROOT / "config/daily_scenarios.json", "/trainer/config/daily_scenarios.json")
    .add_local_file(ROOT / "config/pronunciations.json", "/trainer/config/pronunciations.json")
)
if (ROOT / "data/gtfs/stops.txt").is_file():
    web_image = web_image.add_local_file(ROOT / "data/gtfs/stops.txt", "/trainer/data/gtfs/stops.txt")

app = modal.App(APP_NAME)
state = modal.Volume.from_name(f"{APP_NAME}-state", create_if_missing=True)


@app.cls(image=gpu_image, gpu=GPU, cpu=4, memory=8192, timeout=180,
         min_containers=0, max_containers=1, scaledown_window=60)
class Inference:
    @modal.enter()
    def start(self):
        import httpx

        self.server = None
        self.model_id = None
        self.whisper = None
        self.whisper_warmed = False
        self.http = httpx.Client(base_url="http://127.0.0.1:8080", timeout=110, trust_env=False)

    def load(self, model_id: str):
        import subprocess
        import time

        import httpx

        if self.model_id == model_id and self.server and self.server.poll() is None:
            return
        filename = MODELS[model_id]
        self.stop_server()
        self.server = subprocess.Popen([
            "/app/llama-server", "--model", f"/weights/{filename}", "--host", "127.0.0.1",
            "--port", "8080", "--alias", model_id, "--n-gpu-layers", "99",
            "--ctx-size", "8192", "--parallel", "1", "--jinja",
        ], cwd="/app")
        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline and self.server.poll() is None:
                try:
                    if self.http.get("/health", timeout=2).is_success:
                        self.model_id = model_id
                        return
                except httpx.TransportError:
                    pass
                time.sleep(0.25)
            raise RuntimeError("The CUDA llama-server failed to become ready")
        except BaseException:
            self.stop_server()
            raise

    def stop_server(self):
        import subprocess

        if self.server and self.server.poll() is None:
            self.server.terminate()
            try:
                self.server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.server.kill()
                self.server.wait()
        self.server = None
        self.model_id = None

    @modal.exit()
    def stop(self):
        self.stop_server()
        self.http.close()

    def load_whisper(self):
        from faster_whisper import WhisperModel

        if self.whisper is None:
            self.whisper = WhisperModel(CUDA_WHISPER_DIR, device="cuda", compute_type="float16", cpu_threads=2)
        return self.whisper

    @modal.method()
    def prewarm(self, model_id: str) -> None:
        import logging

        self.load(model_id)
        if self.whisper_warmed:
            return
        try:
            import numpy as np
            from faster_whisper.vad import get_vad_model

            self.load_whisper()
            get_vad_model()
            # Initialize CUDA's encoder and decoder on silence before the microphone is needed.
            segments, _ = self.whisper.transcribe(
                np.zeros(16000, dtype=np.float32), language="en", beam_size=1, temperature=0,
                max_new_tokens=1, without_timestamps=True, vad_filter=False,
            )
            for _ in segments:
                pass
            self.whisper_warmed = True
        except Exception:
            logging.exception("CUDA Whisper could not warm up; CPU transcription is available")

    @modal.method()
    def transcribe(self, wav: bytes) -> dict:
        import io
        import time

        model = self.load_whisper()
        started = time.monotonic()
        segments, _ = model.transcribe(
            io.BytesIO(wav), language="en", beam_size=1, temperature=(0.0, 0.2), repetition_penalty=1.07,
            no_repeat_ngram_size=5, max_new_tokens=120, condition_on_previous_text=False,
            without_timestamps=True, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 350, "speech_pad_ms": 250},
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        return {"text": text, "ms": round((time.monotonic() - started) * 1000), "model": "whisper-large-v3-turbo-cuda"}

    @modal.method()
    def generate(self, model_id: str, messages: list[dict], max_tokens: int, temp: float) -> dict:
        return self.complete(model_id, messages, max_tokens, temp)

    @modal.method()
    def check_steps(self, model_id: str, prompts: list[str]) -> list[str]:
        return [self.complete(model_id, [{"role": "user", "content": p}], 3, 0.0)["text"]
                for p in prompts]

    def complete(self, model_id: str, messages: list[dict], max_tokens: int, temp: float) -> dict:
        import time

        self.load(model_id)
        start = time.monotonic()
        response = self.http.post("/v1/chat/completions", json={
            "model": model_id,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temp,
            "top_p": 0.92,
            "repeat_penalty": 1.08,
            "cache_prompt": True,
        })
        response.raise_for_status()
        result = response.json()
        timings = result.get("timings", {})
        return {
            "text": (result["choices"][0]["message"]["content"] or "").strip(),
            "stats": {
                "model": model_id,
                "gpu": GPU,
                "prompt_tokens": result.get("usage", {}).get("prompt_tokens"),
                "total_ms": round((time.monotonic() - start) * 1000),
                "tokens_per_second": timings.get("predicted_per_second"),
            },
        }


@app.function(image=web_image, cpu=4, memory=6144, timeout=240, min_containers=0,
              max_containers=1, scaledown_window=180, volumes={"/state": state},
              secrets=[modal.Secret.from_name(f"{APP_NAME}-web")])
@modal.asgi_app()
def trainer():
    from base64 import b64encode
    from hmac import compare_digest

    from fastapi import Request
    from fastapi.responses import Response

    from app.main import app as web

    username = os.environ["STATION_AGENT_USERNAME"]
    password = os.environ["STATION_AGENT_PASSWORD"]
    if not username or ":" in username or not password:
        raise ValueError("Set a valid trainer username and password in the Modal web secret")
    expected = b64encode(f"{username}:{password}".encode("utf-8"))
    state_routes = {("POST", "/api/scenarios"), ("PATCH", "/api/settings")}

    @web.middleware("http")
    async def protect_and_persist(request: Request, call_next):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "basic" or not compare_digest(token.encode("utf-8"), expected):
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Station Agent Trainer"'})
        response = await call_next(request)
        if response.status_code < 300 and (
            (request.method, request.url.path) in state_routes
            or (request.method == "DELETE" and request.url.path.startswith("/api/scenarios/"))
        ):
            await state.commit.aio()
        return response

    return web
