# -*- coding: utf-8 -*-
"""
AI Chat Memory - zapis historii rozmowy do pliku JSON.

Wersja: FIX35-CHAT-MEMORY-1

Założenia:
- zapis per-provider (ONLINE/LOCAL)
- limit wiadomości (np. 20)
- bezpieczny zapis (atomic)
"""

from __future__ import annotations
from core.safe import swallow
from typing import List, Dict, Any
import json
import os
import time
from pathlib import Path

from core.ai.privacy import history_enabled, retention_days


def _safe_mkdir(path: Path) -> None:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except Exception:
        swallow('chat_memory')


def _atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_text(text, encoding=encoding)
        tmp.replace(path)
    except Exception:
        # fallback
        try:
            path.write_text(text, encoding=encoding)
        except Exception:
            swallow('chat_memory')


class ChatMemory:
    def __init__(self, settings: dict):
        self.settings = settings or {}

    def _base_dir(self) -> Path:
        # Używamy katalogu ustawień użytkownika (tam gdzie settings.json)
        # Jeśli nie ma - fallback do ./
        try:
            # w projekcie i tak jest: C:\Users\...\ .arduino_editor
            # ale tu bierzemy z settings: nic. więc fallback:
            home = Path.home()
            base = home / ".arduino_editor" / "ai_chat"
            _safe_mkdir(base)
            return base
        except Exception:
            base = Path(".") / "ai_chat"
            _safe_mkdir(base)
            return base

    def _file_path(self, provider: str) -> Path:
        provider = (provider or "ONLINE").upper()
        return self._base_dir() / f"chat_{provider.lower()}.json"

    def _expired(self, path: Path) -> bool:
        days = retention_days(self.settings)
        if days <= 0:
            return False
        try:
            return (time.time() - path.stat().st_mtime) > days * 86400
        except Exception:
            return False

    def purge(self, provider: str) -> bool:
        """Usuwa plik historii. True, jeśli coś usunięto."""
        path = self._file_path(provider)
        try:
            if path.exists():
                path.unlink()
                return True
        except Exception:
            swallow('chat_memory')
        return False

    def load(self, provider: str) -> List[Dict[str, Any]]:
        path = self._file_path(provider)
        if not path.exists():
            return []
        # Zapis wyłączony albo historia przeterminowana → nie wczytujemy i kasujemy ślad na dysku.
        if not history_enabled(self.settings, provider) or self._expired(path):
            self.purge(provider)
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, list):
                # filtruj tylko poprawne
                out = []
                for m in data:
                    if isinstance(m, dict) and "role" in m and "content" in m:
                        out.append({"role": m["role"], "content": str(m["content"])})
                return out
        except Exception:
            return []
        return []

    def save(self, provider: str, messages: List[Dict[str, Any]]) -> None:
        if not history_enabled(self.settings, provider):
            self.purge(provider)   # np. po wyłączeniu zapisu zostaje stary plik
            return
        # limit
        limit = int(self.settings.get("ai_chat_memory_limit", 20) or 20)
        if limit < 5:
            limit = 5
        messages = (messages or [])[-limit:]

        path = self._file_path(provider)
        try:
            _atomic_write_text(path, json.dumps(messages, ensure_ascii=False, indent=2))
            try:
                os.chmod(path, 0o600)   # na Windows bez znaczenia, na Linuksie/macOS tylko właściciel
            except Exception:
                pass
        except Exception:
            swallow('chat_memory')

    def clear(self, provider: str) -> None:
        path = self._file_path(provider)
        try:
            if path.exists():
                path.unlink()
        except Exception:
            swallow('chat_memory')
