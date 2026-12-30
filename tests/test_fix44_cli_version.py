#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX44: arduino-cli 1.6.1 – wpisane sumy SHA-256, nazwy archiwów dla platform,
odczyt `core list --format json` w obu formatach. Test online: STUDIOINO_ONLINE_TESTS=1.
"""
import os
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


from cli.arduino_cli import ArduinoCLIManager  # noqa: E402

M = ArduinoCLIManager
cli = M.__new__(M)

print("[1] wpisane sumy")
check(M.CLI_VERSION == "1.6.1", "wersja arduino-cli 1.6.1")
check(all(re.fullmatch(r"[0-9a-f]{64}", h) for h in M.PINNED_SHA256.values()), "każda suma to 64 znaki hex")
check(all(k.startswith(f"arduino-cli_{M.CLI_VERSION}_") for k in M.PINNED_SHA256), "wpisy dotyczą bieżącej wersji")
check(len(set(M.PINNED_SHA256.values())) == len(M.PINNED_SHA256), "sumy się nie powtarzają")

print("[2] nazwa archiwum dla platformy")
orig_plat, orig_machine = sys.platform, platform.machine
try:
    for plat, machine, want in (
        ("win32", "AMD64", "arduino-cli_1.6.1_Windows_64bit.zip"),
        ("darwin", "x86_64", "arduino-cli_1.6.1_macOS_64bit.tar.gz"),
        ("darwin", "arm64", "arduino-cli_1.6.1_macOS_ARM64.tar.gz"),
        ("linux", "x86_64", "arduino-cli_1.6.1_Linux_64bit.tar.gz"),
        ("linux", "aarch64", "arduino-cli_1.6.1_Linux_ARM64.tar.gz"),
    ):
        sys.platform = plat
        platform.machine = lambda m=machine: m
        got = cli._archive_name()
        check(got == want and got in M.PINNED_SHA256, f"{plat}/{machine} → {want} (z wpisaną sumą)")
finally:
    sys.platform, platform.machine = orig_plat, orig_machine

print("[3] _expected_sha256 używa wpisanych sum bez sieci")
import urllib.request  # noqa: E402
orig = urllib.request.urlopen
urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(AssertionError("nie powinno być sieci"))
try:
    name = "arduino-cli_1.6.1_Linux_64bit.tar.gz"
    check(cli._expected_sha256(name) == M.PINNED_SHA256[name], "suma z kodu, bez pobierania checksums")
finally:
    urllib.request.urlopen = orig

print("[4] core list --format json: obiekt i lista")
cases = {
    "obiekt platforms (CLI 1.x)": '{"platforms":[{"id":"esp32:esp32","installed_version":"3.0.0"}],"warnings":["x"]}',
    "stara lista": '[{"ID":"arduino:avr"}]',
}
for label, out in cases.items():
    cid = "esp32:esp32" if "obiekt" in label else "arduino:avr"
    cli._run_simple = lambda args, timeout=0, o=out: (0, o)
    check(cli.is_core_installed(cid) is True, f"{label}: znajduje zainstalowany rdzeń")
    check(cli.is_core_installed("nie:ma") is False or "nie:ma" in out, f"{label}: nie zgłasza brakującego rdzenia")
cli._run_simple = lambda args, timeout=0: (0, '{"platforms":[],"warnings":["Error initializing"]}') if "json" in args else (0, "")
check(cli.is_core_installed("esp32:esp32") is False, "puste platforms + ostrzeżenia = brak rdzenia (bez wyjątku)")

if os.environ.get("STUDIOINO_ONLINE_TESTS") == "1":
    print("[5] online: prawdziwe pobranie i uruchomienie")
    tmp = tempfile.mkdtemp(prefix="fix44_")
    os.environ["HOME"] = tmp
    m = ArduinoCLIManager()
    exe = m.ensure_cli()
    out = subprocess.run([exe, "version"], capture_output=True, text=True, timeout=30).stdout
    check("1.6.1" in out, "pobrany arduino-cli raportuje wersję 1.6.1")
else:
    print("[5] online: pominięty (STUDIOINO_ONLINE_TESTS=1 go włącza)")
print("RESULT: FIX44 = PASS")
