# -*- coding: utf-8 -*-
"""Pomocnik: zamiast cichego `except Exception: pass` zostawia ślad w logu (DEBUG)."""
import logging

_log = logging.getLogger("ArduinoEditor")


def swallow(where: str = "") -> None:
    """Wywołuj wewnątrz bloku except – zapisuje wyjątek na poziomie DEBUG (tanio, gdy DEBUG wyłączony)."""
    if _log.isEnabledFor(logging.DEBUG):
        _log.debug("Zignorowany wyjątek %s", where, exc_info=True)
