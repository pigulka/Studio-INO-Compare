#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – core.utils."""

import os
import sys
import subprocess
from typing import Dict, Optional, Union
from pathlib import Path

from core.logger import logger
from core.config import SettingsManager
from core.constants import ANSI_RE  # FIX33: wcześniej brak importu → strip_ansi nic nie robiło
from core.file_io import load_code  # noqa: F401  (FIX31: jedno źródło odczytu plików)


def strip_ansi(text: str) -> str:
    try:
        return ANSI_RE.sub('', text or '')
    except Exception:
        return text or ''


def _get_proxy_env(settings: Optional[SettingsManager] = None) -> Dict[str, str]:
    """Zmienne proxy dla arduino-cli na podstawie ustawienia 'proxy' (np. http://host:port)."""
    env = {}
    if settings is None:
        try:
            settings = SettingsManager()
        except Exception:
            settings = None
    if settings:
        proxy = settings.get('proxy')
        if proxy:
            env['HTTP_PROXY'] = proxy
            env['HTTPS_PROXY'] = proxy
    return env

def _safe_open_path(path: Union[str, Path]) -> None:
    try:
        if not path:
            return
        path_str = str(path)
        path_obj = Path(path_str)
        if not path_obj.exists():
            logger.warning(f"Ścieżka nie istnieje: {path_str}")
            return
           
        if sys.platform.startswith("win"):
            os.startfile(path_str)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path_str])
        else:
            subprocess.Popen(["xdg-open", path_str])
    except Exception as e:
        logger.error(f"Błąd otwierania ścieżki {path}: {e}")


# ============================================================================
# FUNKCJE PARSOWANIA OUTPUTU CLI (bez zmian)
# ============================================================================

def _hex4(x: Optional[int]) -> str:
    if x is None:
        return "????"
    return f"{x:04X}"


# ============================================================================
# WALIDATOR SKŁADNI (bez zmian)
# ============================================================================
