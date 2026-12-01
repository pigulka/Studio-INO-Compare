#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnostyka urządzeń USB-UART niewidocznych jako port COM.

FIX23: pyserial widzi tylko urządzenia, które dostały poprawny sterownik/port COM.
Na Windows dodatkowo pytamy warstwę PnP o znane mostki USB-UART, aby wykryć
np. CH340 z kodem 28 (brak sterownika) bez uprawnień administratora.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any, Dict, List


_KNOWN_USB_SERIAL = {
    ("1a86", "7523"): {
        "chip": "CH340/CH341",
        "driver": "CH341SER",
    },
    ("1a86", "5523"): {
        "chip": "CH340/CH341",
        "driver": "CH341SER",
    },
    ("10c4", "ea60"): {
        "chip": "CP210x",
        "driver": "Silicon Labs CP210x VCP",
    },
    ("0403", "6001"): {
        "chip": "FTDI FT232",
        "driver": "FTDI VCP",
    },
}

_VID_PID_RE = re.compile(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})")


def _normalize_json_rows(raw: str) -> List[Dict[str, Any]]:
    """Normalizuje wynik ConvertTo-Json: brak/dict/list -> lista słowników."""
    raw = (raw or "").strip()
    if not raw:
        return []
    data = json.loads(raw)
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    return []


def scan_windows_usb_serial_issues(*, timeout: float = 4.0, runner=None) -> List[Dict[str, Any]]:
    """Zwraca znane urządzenia USB-UART z błędem PnP.

    Funkcja jest tylko diagnostyczna: niczego nie instaluje i nie wymaga
    uprawnień administratora. Na systemach innych niż Windows zwraca [].
    """
    if os.name != "nt" and runner is None:
        return []

    if runner is None:
        runner = subprocess.run

    # Win32_PnPEntity udostępnia ConfigManagerErrorCode (np. 28 = brak sterownika).
    ps = (
        "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false);"
        "$OutputEncoding=[Console]::OutputEncoding;"
        "$ErrorActionPreference='Stop';"
        "$d=Get-CimInstance Win32_PnPEntity | "
        "Where-Object {$_.PNPDeviceID -like 'USB\\VID_*'} | "
        "Select-Object Name,PNPDeviceID,ConfigManagerErrorCode;"
        "$d | ConvertTo-Json -Compress"
    )

    try:
        proc = runner(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if getattr(proc, "returncode", 1) != 0:
            return []
        rows = _normalize_json_rows(getattr(proc, "stdout", ""))
    except Exception:
        return []

    issues: List[Dict[str, Any]] = []
    for row in rows:
        instance_id = str(row.get("PNPDeviceID") or "")
        match = _VID_PID_RE.search(instance_id)
        if not match:
            continue

        vid, pid = (match.group(1).lower(), match.group(2).lower())
        known = _KNOWN_USB_SERIAL.get((vid, pid))
        if not known:
            continue

        try:
            code = int(row.get("ConfigManagerErrorCode") or 0)
        except (TypeError, ValueError):
            code = 0

        # Kod 0 = urządzenie działa poprawnie i zwykle będzie widoczne przez pyserial.
        if code == 0:
            continue

        issue = {
            "name": str(row.get("Name") or known["chip"]),
            "instance_id": instance_id,
            "vid": vid,
            "pid": pid,
            "vidpid": f"{vid}:{pid}",
            "chip": known["chip"],
            "driver": known["driver"],
            "problem_code": code,
            "missing_driver": code == 28,
        }
        issues.append(issue)

    return issues


def format_port_issue(issue: Dict[str, Any]) -> str:
    """Czytelny komunikat dla statusbara/logu."""
    chip = issue.get("chip", "USB-UART")
    vid = str(issue.get("vid", "????")).upper()
    pid = str(issue.get("pid", "????")).upper()
    code = issue.get("problem_code", "?")
    driver = issue.get("driver", "właściwy sterownik")

    if issue.get("missing_driver"):
        return (
            f"{chip} wykryty (VID {vid}, PID {pid}), ale Windows zgłasza Kod 28: "
            f"brak sterownika {driver}. Instalacja sterownika zwykle wymaga administratora."
        )
    return (
        f"{chip} wykryty (VID {vid}, PID {pid}), ale Windows zgłasza błąd urządzenia "
        f"(Kod {code})."
    )
