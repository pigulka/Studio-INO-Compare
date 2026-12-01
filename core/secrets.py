# -*- coding: utf-8 -*-
"""
Przechowywanie kluczy API (FIX37).

Wcześniej klucz OpenAI leżał jawnym tekstem w ~/.arduino_editor/settings.json.
Kolejność źródeł przy odczycie:
  1. zmienna środowiskowa (OPENAI_API_KEY / STUDIOINO_LOCAL_AI_API_KEY),
  2. systemowy magazyn poświadczeń przez pakiet `keyring`
     (Windows: Menedżer poświadczeń, macOS: Pęk kluczy, Linux: Secret Service),
  3. settings.json – tylko gdy magazyn jest niedostępny (zgodność wstecz).
Klucz znaleziony w settings.json jest przy pierwszym odczycie przenoszony do
magazynu i usuwany z pliku.
"""
from __future__ import annotations

from core.safe import swallow
import os
from typing import Optional

SERVICE = "StudioINOcompare"
SECRET_KEYS = {
    "openai_api_key": "OPENAI_API_KEY",
    "local_ai_api_key": "STUDIOINO_LOCAL_AI_API_KEY",
}

_keyring_override = None  # testy mogą podstawić własny magazyn


def _logger():
    try:
        from core.logger import logger
        return logger
    except Exception:  # pragma: no cover
        import logging
        return logging.getLogger("ArduinoEditor")


def _keyring():
    """Zwraca moduł keyring z działającym magazynem albo None."""
    if _keyring_override is not None:
        return _keyring_override
    try:
        import keyring
        from keyring.backends import fail
        kr = keyring.get_keyring()
        if isinstance(kr, fail.Keyring) or getattr(kr, "priority", 1) <= 0:
            return None
        return keyring
    except Exception:
        return None


def keyring_available() -> bool:
    return _keyring() is not None


def storage_label() -> str:
    if keyring_available():
        return "systemowy magazyn poświadczeń"
    return "settings.json (jawny tekst – zainstaluj pakiet „keyring”)"


def is_secret(name: str) -> bool:
    return name in SECRET_KEYS


def env_value(name: str) -> str:
    var = SECRET_KEYS.get(name)
    return (os.environ.get(var, "") if var else "").strip()


def get_secret(name: str, data: dict) -> str:
    """Odczyt klucza; `data` to słownik ustawień (dla migracji/fallbacku)."""
    env = env_value(name)
    if env:
        return env
    kr = _keyring()
    plain = (data.get(name) or "").strip() if isinstance(data.get(name), str) else ""
    if kr is not None:
        try:
            val = kr.get_password(SERVICE, name)
        except Exception as e:
            _logger().warning(f"Magazyn poświadczeń niedostępny ({e}) – używam settings.json")
            return plain
        if val:
            if plain:
                data[name] = ""  # sprzątanie po migracji z innej maszyny
            return val
        if plain:
            # migracja: settings.json → magazyn, usunięcie jawnego tekstu
            try:
                kr.set_password(SERVICE, name, plain)
                data[name] = ""
                data["_secrets_migrated"] = True
                _logger().info(f"Przeniesiono {name} z settings.json do magazynu poświadczeń")
            except Exception as e:
                _logger().warning(f"Nie udało się przenieść {name} do magazynu: {e}")
            return plain
        return ""
    return plain


def set_secret(name: str, value: str, data: dict) -> str:
    """Zapis klucza. Zwraca opis miejsca, gdzie został zapisany."""
    value = (value or "").strip()
    kr = _keyring()
    if kr is not None:
        try:
            if value:
                kr.set_password(SERVICE, name, value)
            else:
                try:
                    kr.delete_password(SERVICE, name)
                except Exception:
                    swallow('secrets')
            data[name] = ""
            return storage_label()
        except Exception as e:
            _logger().warning(f"Zapis do magazynu poświadczeń nieudany ({e}) – używam settings.json")
    data[name] = value
    return "settings.json (jawny tekst)"


def mask(value: Optional[str]) -> str:
    """Do logów/komunikatów: sk-ab…wxyz."""
    v = (value or "").strip()
    if len(v) <= 8:
        return "•" * len(v)
    return f"{v[:4]}…{v[-4:]}"
