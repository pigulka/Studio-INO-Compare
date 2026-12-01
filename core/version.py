# -*- coding: utf-8 -*-
"""Jedno źródło prawdy o wersji i ścieżkach zasobów (FIX40)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "StudioINOcompare"
VERSION = "FIX41"            # numer wydania pokazywany w „O programie”
FILE_VERSION = (1, 41, 0, 0)  # wersja w metadanych pliku .exe


def is_frozen() -> bool:
    """True, gdy program działa jako zbudowany plik wykonywalny (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def base_dir() -> Path:
    """Katalog z zasobami: _MEIPASS w paczce PyInstaller, w przeciwnym razie korzeń projektu."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)))
    return Path(__file__).resolve().parents[1]


def resource_path(*parts: str) -> Path:
    return base_dir().joinpath(*parts)
