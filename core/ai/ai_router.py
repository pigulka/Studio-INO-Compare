# -*- coding: utf-8 -*-
"""
AI Router – jednolite API dla UI. Cała logika HTTP jest w core/ai/engine.py (FIX38).

  LOCAL  = Ollama (/api/chat) lub Open WebUI / LM Studio (OpenAI-compatible)
  ONLINE = OpenAI

Klucze w settings: local_ai_url, local_ai_model, local_ai_mode, local_ai_api_key,
ollama_url, ollama_model (zgodność wstecz), openai_api_key, openai_model, ai_timeout_s.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from core.ai.engine import make_backend


@dataclass
class AIResponse:
    ok: bool
    text: str
    error: str = ""
    provider: str = ""
    model: str = ""
    usage: Optional[dict] = None


class AIRouter:
    def __init__(self, settings=None, overrides: Optional[dict] = None):
        self.settings = settings if settings is not None else {}
        self.overrides = overrides or {}

    def send(self, prompt: str, provider: str = "LOCAL", messages=None) -> AIResponse:
        """`prompt` – pełna treść ostatniej wiadomości (z załącznikami);
        `messages` – historia rozmowy (dla LOCAL i ONLINE jednakowo)."""
        provider = (provider or "LOCAL").strip().upper()
        try:
            backend = make_backend(provider, self.settings, self.overrides)
        except ValueError as e:
            return AIResponse(False, "", str(e), provider, "")
        res = backend.ask(prompt, messages)
        return AIResponse(res.ok, res.text, res.error, res.provider or provider, res.model, res.usage)
