"""Local MLX LLM engine.

- One dedicated thread for all MLX work (LLM + Kokoro TTS): MLX streams are thread-bound and this
  guarantees one generation at a time on a 16 GB Mac.
- Switchable models (Settings): only installed folders under models/llm are offered.
- Per-session prompt cache: each new turn only prefills the tokens that changed, so replies start fast.
"""
from __future__ import annotations

import gc
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LLM_DIR = ROOT / "models" / "llm"
STATE_DIR = Path(os.environ.get("STATION_AGENT_STATE", ROOT / "data"))
MODAL_APP = os.environ.get("STATION_AGENT_MODAL")

MODEL_INFO = {
    "Qwen3-4B-Instruct-2507-4bit": {"label": "Qwen3 4B Instruct (balanced, default)", "speed": "fast", "thinking": False},
    "Llama-3.2-3B-Instruct-4bit": {"label": "Llama 3.2 3B (fastest)", "speed": "fastest", "thinking": False},
}

EXEC = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")


def installed() -> list[dict]:
    if MODAL_APP:
        return [{"id": mid, **info} for mid, info in MODEL_INFO.items()]
    out = []
    for p in sorted(LLM_DIR.iterdir()) if LLM_DIR.exists() else []:
        if (p / "config.json").exists() and list(p.glob("*.safetensors")):
            info = MODEL_INFO.get(p.name, {"label": p.name, "speed": "?", "thinking": False})
            out.append({"id": p.name, **info})
    return out


class Engine:
    def __init__(self) -> None:
        self.models: dict[str, tuple] = {}     # id -> (model, tokenizer)
        self.caches: dict[str, dict] = {}       # session key -> {"model": id, "cache": [...], "tokens": [...]}
        self.last_stats: dict = {}

    # all methods below run on the MLX thread
    def _load(self, mid: str):
        if mid not in self.models:
            from mlx_lm import load
            t = time.time()
            self.models[mid] = load(str(LLM_DIR / mid))
            self.last_stats[f"load_{mid}"] = round(time.time() - t, 2)
        return self.models[mid]

    def _unload_others(self, keep: set[str]) -> None:
        for mid in list(self.models):
            if mid not in keep:
                del self.models[mid]
                for k in [k for k, v in self.caches.items() if v["model"] == mid]:
                    del self.caches[k]
        gc.collect()
        try:
            import mlx.core as mx
            mx.clear_cache()
        except Exception:
            pass

    def _render(self, mid: str, tok, messages: list[dict]) -> str:
        kwargs = {}
        if MODEL_INFO.get(mid, {}).get("thinking"):
            kwargs["enable_thinking"] = False      # Qwen3 hybrid models: answer directly
        return tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False, **kwargs)

    def _generate(self, mid: str, messages: list[dict], max_tokens: int, temp: float, cache_key: str | None) -> dict:
        from mlx_lm import stream_generate
        from mlx_lm.models.cache import can_trim_prompt_cache, make_prompt_cache, trim_prompt_cache
        from mlx_lm.sample_utils import make_logits_processors, make_sampler

        model, tok = self._load(mid)
        prompt = self._render(mid, tok, messages)
        ids = tok.encode(prompt, add_special_tokens=False) if hasattr(tok, "encode") else tok(prompt)
        entry = self.caches.get(cache_key) if cache_key else None
        reused = 0
        if entry and entry["model"] == mid and can_trim_prompt_cache(entry["cache"]):
            old = entry["tokens"]
            n = 0
            for a, b in zip(old, ids):
                if a != b:
                    break
                n += 1
            n = min(n, len(ids) - 1)
            trim_prompt_cache(entry["cache"], len(old) - n)
            cache, feed, reused = entry["cache"], ids[n:], n
        else:
            cache, feed = make_prompt_cache(model), ids
        t0 = time.perf_counter()
        first = None
        text, last, gen_ids = [], None, []
        for resp in stream_generate(model, tok, feed, max_tokens=max_tokens, prompt_cache=cache,
                                    sampler=make_sampler(temp=temp, top_p=0.92),
                                    logits_processors=make_logits_processors(repetition_penalty=1.08)):
            if first is None:
                first = time.perf_counter()
            text.append(resp.text)
            gen_ids.append(resp.token)
            last = resp
        if cache_key:
            self.caches[cache_key] = {"model": mid, "cache": cache, "tokens": list(ids) + gen_ids}
        stats = {"model": mid, "prompt_tokens": len(ids), "reused_tokens": reused,
                 "first_token_ms": round((first - t0) * 1000) if first else None,
                 "total_ms": round((time.perf_counter() - t0) * 1000),
                 "tokens_per_second": round(last.generation_tps, 1) if last else None}
        self.last_stats["last"] = stats
        return {"text": "".join(text).strip(), "stats": stats}

    # public (blocking) API — callers should run these via asyncio.to_thread
    def generate(self, mid: str, messages: list[dict], max_tokens: int = 160, temp: float = 0.8,
                 cache_key: str | None = None) -> dict:
        return EXEC.submit(self._generate, mid, messages, max_tokens, temp, cache_key).result()

    def ensure(self, mids: list[str]) -> None:
        EXEC.submit(lambda: (self._unload_others(set(mids)), [self._load(m) for m in mids])).result()

    def drop_cache(self, key: str) -> None:
        self.caches.pop(key, None)

    def loaded(self) -> list[str]:
        return list(self.models)


if MODAL_APP:
    from .modal_llm import ModalEngine

    ENGINE = ModalEngine(MODAL_APP, frozenset(MODEL_INFO))
else:
    ENGINE = Engine()
