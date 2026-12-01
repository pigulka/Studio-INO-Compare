#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Auto-generated module (R50 split v2)"""

from core.safe import swallow
import logging
from .config import Config

try:
    Config.APP_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    swallow('logger')

# Konfiguracja handlerów jest w core.config (_setup_logging) – tu tylko pobieramy logger.
logger = logging.getLogger('ArduinoEditor')


# API zgodne z resztą aplikacji

def get_logger(name: str = 'ArduinoEditor'):
    """Zwraca logger aplikacji.

    Utrzymujemy kompatybilność z modułami, które importują get_logger.
    """
    try:
        return logging.getLogger(name)
    except Exception:
        return logger
