#!/usr/bin/env python3
"""FIX23 regression: Windows PnP USB-UART diagnostics."""

import json
from types import SimpleNamespace

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from core.port_diagnostics import scan_windows_usb_serial_issues, format_port_issue


def fake_runner_ch340(*args, **kwargs):
    payload = {
        "Name": "USB-SERIAL CH340",
        "PNPDeviceID": r"USB\\VID_1A86&PID_7523\\5&123",
        "ConfigManagerErrorCode": 28,
    }
    return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")


def fake_runner_ok(*args, **kwargs):
    payload = {
        "Name": "USB-SERIAL CH340 (COM5)",
        "PNPDeviceID": r"USB\\VID_1A86&PID_7523\\5&123",
        "ConfigManagerErrorCode": 0,
    }
    return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")


def main():
    issues = scan_windows_usb_serial_issues(runner=fake_runner_ch340)
    assert len(issues) == 1, issues
    issue = issues[0]
    assert issue["vidpid"] == "1a86:7523"
    assert issue["problem_code"] == 28
    assert issue["missing_driver"] is True
    assert issue["driver"] == "CH341SER"

    text = format_port_issue(issue)
    assert "CH340/CH341" in text
    assert "Kod 28" in text
    assert "CH341SER" in text
    assert "administratora" in text

    assert scan_windows_usb_serial_issues(runner=fake_runner_ok) == []
    print("FIX23 port diagnostics: PASS")


if __name__ == "__main__":
    main()
