# -*- coding: utf-8 -*-
"""
Prywatność AI (FIX42):
- jednorazowa zgoda na wysyłanie kodu do zewnętrznego API (OpenAI),
- zasady przechowywania historii czatu (osobno ONLINE i LOCAL, czas przechowywania).
"""
from __future__ import annotations

from typing import Any

CONSENT_KEY = "ai_online_consent"
SAVE_ONLINE_KEY = "ai_chat_save_online"
SAVE_LOCAL_KEY = "ai_chat_save_local"
RETENTION_KEY = "ai_chat_retention_days"
DEFAULT_RETENTION_DAYS = 30

CONSENT_TEXT = (
    "Tryb ONLINE wysyła treść zapytania do serwerów OpenAI (api.openai.com).\n\n"
    "Razem z pytaniem mogą pójść: log kompilacji, zaznaczony fragment i cały plik – "
    "w zależności od zaznaczonych opcji „dołącz”. W szkicach bywają hasła WiFi, "
    "klucze API i adresy, więc sprawdź je przed wysłaniem.\n\n"
    "Jeśli kod ma zostać na Twoim komputerze, przełącz dostawcę na LOCAL (Ollama).\n\n"
    "Czy zgadzasz się na wysyłanie do OpenAI?"
)


def _get(settings: Any, key: str, default: Any = None) -> Any:
    try:
        return settings.get(key, default)
    except Exception:
        return default


def _set(settings: Any, key: str, value: Any) -> None:
    try:
        if hasattr(settings, "set"):
            settings.set(key, value)
        else:
            settings[key] = value
        if hasattr(settings, "save"):
            settings.save()
    except Exception:
        pass


def online_consent_given(settings: Any) -> bool:
    return bool(_get(settings, CONSENT_KEY, False))


def ensure_online_consent(settings: Any, ask=None) -> bool:
    """True, gdy wolno wysyłać do OpenAI. Pyta tylko raz; zgodę zapamiętuje w ustawieniach.

    `ask` – funkcja (tekst) -> bool; domyślnie okno Tk (askyesno). W testach podajemy własną.
    """
    if online_consent_given(settings):
        return True
    if ask is None:
        from tkinter import messagebox

        def ask(text: str) -> bool:
            return bool(messagebox.askyesno("Wysyłanie kodu do OpenAI", text, icon="warning"))
    try:
        ok = bool(ask(CONSENT_TEXT))
    except Exception:
        ok = False
    if ok:
        _set(settings, CONSENT_KEY, True)
    return ok


MAX_ATTACH_CHARS = 200_000


def clip_attachment(text: str, limit: int = MAX_ATTACH_CHARS) -> str:
    """Przycina doklejany log/plik, żeby jedno zapytanie nie wysyłało megabajtów do API."""
    text = text or ""
    if len(text) <= limit:
        return text
    cut = len(text) - limit
    return text[:limit] + f"\n[... ucięto {cut} znaków – załącznik przekroczył limit {limit} ...]"


def history_enabled(settings: Any, provider: str) -> bool:
    """ONLINE: domyślnie NIE zapisujemy rozmów na dysku; LOCAL: domyślnie tak."""
    if (provider or "ONLINE").upper() == "ONLINE":
        return bool(_get(settings, SAVE_ONLINE_KEY, False))
    return bool(_get(settings, SAVE_LOCAL_KEY, True))


def retention_days(settings: Any) -> int:
    try:
        d = int(_get(settings, RETENTION_KEY, DEFAULT_RETENTION_DAYS))
    except Exception:
        d = DEFAULT_RETENTION_DAYS
    return max(0, d)  # 0 = bez wygasania
