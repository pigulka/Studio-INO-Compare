# -*- coding: utf-8 -*-
"""Ikona okna i identyfikator aplikacji (FIX40)."""
from __future__ import annotations

import logging
import sys

from core.version import APP_NAME, resource_path

log = logging.getLogger("ArduinoEditor")
_KEEP = []   # Tk usuwa obraz, gdy brak referencji


def set_app_user_model_id() -> None:
    """Windows: osobna ikona na pasku zadań (zamiast ikony python.exe)."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{APP_NAME}.Editor")
    except Exception:
        log.debug("AppUserModelID nieustawione", exc_info=True)


def apply_window_icon(root) -> bool:
    """Ustawia ikonę głównego okna i wszystkich okien dialogowych. Zwraca True, gdy się udało."""
    ok = False
    png, ico = resource_path("assets", "icon.png"), resource_path("assets", "icon.ico")
    try:
        if sys.platform.startswith("win") and ico.exists():
            root.iconbitmap(default=str(ico))
            ok = True
    except Exception:
        log.debug("iconbitmap nieudane", exc_info=True)
    try:
        if png.exists():
            import tkinter as tk
            img = tk.PhotoImage(file=str(png))
            root.iconphoto(True, img)
            _KEEP.append(img)
            ok = True
    except Exception:
        log.debug("iconphoto nieudane", exc_info=True)
    return ok
