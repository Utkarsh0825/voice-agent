"""Bridge from the trainer to its private Modal GPU worker."""
from __future__ import annotations

import modal


class ModalEngine:
    def __init__(self, app_name: str, model_ids: frozenset[str]) -> None:
        self.model_ids = model_ids
        self.worker = modal.Cls.from_name(app_name, "Inference")()

    def generate(self, mid: str, messages: list[dict], max_tokens: int = 160, temp: float = 0.8,
                 cache_key: str | None = None) -> dict:
        self.ensure([mid])
        return self.worker.generate.remote(mid, messages, max_tokens, temp)

    def transcribe(self, wav: bytes) -> dict:
        return self.worker.transcribe.remote(wav)

    def check_steps(self, mid: str, prompts: list[str]) -> list[str]:
        self.ensure([mid])
        return self.worker.check_steps.remote(mid, prompts)

    def prewarm(self, mid: str) -> None:
        self.ensure([mid])
        self.worker.prewarm.remote(mid)

    def ensure(self, mids: list[str]) -> None:
        if not self.model_ids.issuperset(mids):
            raise ValueError("The requested model is not available on Modal")

    def drop_cache(self, key: str) -> None:
        # llama.cpp reuses matching prompt prefixes in its own inference slot.
        pass
