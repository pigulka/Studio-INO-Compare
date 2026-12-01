# -*- coding: utf-8 -*-
"""
Ollama helper - pobieranie listy modeli.

Wersja: FIX35-OLLAMA-HELPER-1
"""

from __future__ import annotations
from typing import List

from core.ai.http_json import get_json


def get_ollama_models(ollama_url_base: str = "http://127.0.0.1:11434") -> List[str]:
    """
    Zwraca listę modeli z Ollama (/api/tags).
    """
    base = (ollama_url_base or "").strip()
    if not base:
        base = "http://127.0.0.1:11434"
    if base.endswith("/"):
        base = base[:-1]

    # jeśli user poda /api/generate -> obetnij
    if base.endswith("/api/generate"):
        base = base[:-len("/api/generate")]

    url = base + "/api/tags"

    try:
        r = get_json(url, timeout=3)
        if r.status_code != 200:
            return []
        data = r.json()
        models = []
        for m in data.get("models", []):
            name = m.get("name")
            if name:
                models.append(str(name))
        return sorted(set(models))
    except Exception:
        return []
