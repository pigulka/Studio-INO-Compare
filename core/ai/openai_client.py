# -*- coding: utf-8 -*-
"""
OpenAI Client (ONLINE) – cienka nakładka zgodności na core.ai.engine.OpenAIBackend (FIX38).
"""
from __future__ import annotations

from dataclasses import dataclass

from core.ai.engine import OpenAIBackend, DEFAULT_OPENAI_MODEL


@dataclass
class OpenAIResult:
    ok: bool
    text: str
    error: str = ""
    model: str = ""


class OpenAIClient:
    def __init__(self, api_key: str, model: str = DEFAULT_OPENAI_MODEL):
        self.api_key = (api_key or "").strip()
        self.model = (model or DEFAULT_OPENAI_MODEL).strip()

    def _backend(self) -> OpenAIBackend:
        return OpenAIBackend(self.api_key, self.model)

    def send(self, prompt: str, system: str = "Jesteś pomocnym asystentem programowania.") -> OpenAIResult:
        r = self._backend().ask(prompt, None, system)
        return OpenAIResult(r.ok, r.text, r.error, r.model or self.model)

    def send_messages(self, messages, temperature=None) -> OpenAIResult:
        r = self._backend().chat(list(messages))
        return OpenAIResult(r.ok, r.text, r.error, r.model or self.model)
