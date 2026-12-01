#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX40 – wydanie .exe:
- jedno źródło wersji (core/version.py) zgodne z CHANGELOG, „O programie” i metadanymi .exe,
- ikony: poprawny .ico (PNG w środku) i .png 256x256,
- spec PyInstaller i skrypty budowania istnieją i są spójne,
- run.py: --version i --selftest (kod wyjścia, plik wyniku),
- tryb „zamrożony”: ścieżki zasobów z _MEIPASS, brak pip install w paczce.
Uruchamiać pod X (xvfb-run) albo normalnie na Windows.
"""
import ast
import os
import re
import struct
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


def test_version():
    from core import version as v
    top = re.search(r"^## (FIX\d+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    check(v.VERSION == top, f"VERSION ({v.VERSION}) = najnowszy wpis CHANGELOG ({top})")
    check(v.FILE_VERSION[1] == int(v.VERSION[3:]), "wersja pliku .exe zgodna z numerem FIX")
    check(not v.is_frozen(), "z kodu źródłowego is_frozen() == False")
    check(v.resource_path("assets", "icon.png").exists(), "resource_path wskazuje zasoby w projekcie")
    sys.frozen, sys._MEIPASS = True, tempfile.gettempdir()
    try:
        check(v.is_frozen() and v.base_dir() == Path(tempfile.gettempdir()), "w paczce zasoby z _MEIPASS")
    finally:
        del sys.frozen, sys._MEIPASS
    sys.path.insert(0, str(ROOT / "packaging"))
    import make_version_info as mvi
    p = mvi.write(Path(tempfile.mkdtemp()) / "vi.txt")
    txt = p.read_text(encoding="utf-8")
    check(v.VERSION in txt and str(tuple(v.FILE_VERSION)) in txt, "plik wersji .exe zawiera numer wydania")
    ast.parse(txt.replace("# UTF-8", "").strip())
    check(True, "plik wersji .exe jest poprawnym kodem Pythona (VSVersionInfo)")


def test_icons():
    ico = (ROOT / "assets" / "icon.ico").read_bytes()
    r, t, n = struct.unpack("<HHH", ico[:6])
    check((r, t) == (0, 1) and n >= 6, f"icon.ico: nagłówek poprawny, {n} rozmiarów")
    sizes = []
    for i in range(n):
        w, h, _, _, _, bpp, ln, off = struct.unpack("<BBBBHHII", ico[6 + 16 * i:22 + 16 * i])
        sizes.append(w or 256)
        check(ico[off:off + 8] == b"\x89PNG\r\n\x1a\n" and off + ln <= len(ico), f"wpis {w or 256}px to poprawny PNG") \
            if i in (0, n - 1) else None
    check(16 in sizes and 32 in sizes and 256 in sizes, f"są rozmiary 16/32/256 ({sizes})")
    png = (ROOT / "assets" / "icon.png").read_bytes()
    check(png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", png[16:24]) == (256, 256), "icon.png 256x256")


def test_spec_and_scripts():
    spec = (ROOT / "packaging" / "StudioINOcompare.spec").read_text(encoding="utf-8")
    ast.parse(spec)
    check("run.py" in spec and "console=False" in spec and "assets" in spec, "spec: run.py, bez konsoli, zasoby")
    check("collect_submodules(\"serial\")" in spec, "spec: ukryte importy pyserial")
    for f in ("packaging/build_exe.bat", "packaging/make_icon.py", ".github/workflows/build-windows.yml"):
        check((ROOT / f).exists(), f"istnieje {f}")
    check("--selftest" in (ROOT / ".github/workflows/build-windows.yml").read_text(encoding="utf-8"),
          "CI uruchamia selftest zbudowanego .exe")
    check("keyring" in (ROOT / "requirements.txt").read_text(encoding="utf-8"), "keyring w requirements.txt")


def test_run_py():
    env = dict(os.environ)
    out = Path(tempfile.mkdtemp()) / "st.txt"
    env["STUDIOINO_SELFTEST_OUT"] = str(out)
    env["HOME"] = env["USERPROFILE"] = tempfile.mkdtemp()
    r = subprocess.run([sys.executable, str(ROOT / "run.py"), "--version"], capture_output=True, text=True, env=env)
    from core.version import VERSION
    check(r.returncode == 0 and VERSION in r.stdout, f"run.py --version → {r.stdout.strip()}")
    r = subprocess.run([sys.executable, str(ROOT / "run.py"), "--selftest"], capture_output=True, text=True,
                       env=env, timeout=120)
    check(r.returncode == 0 and "SELFTEST OK" in r.stdout, "run.py --selftest kończy się kodem 0")
    check(out.exists() and "SELFTEST OK" in out.read_text(encoding="utf-8"), "wynik selftestu zapisany do pliku")


def test_frozen_guard_and_about():
    from tkinter import messagebox
    import subprocess as sp
    import ui.main_window as mw
    from core.version import VERSION
    shown = []
    messagebox.showinfo = lambda t, m, **k: shown.append(("info", m))
    messagebox.showerror = lambda t, m, **k: shown.append(("error", m))
    messagebox.askyesno = lambda *a, **k: shown.append(("ask", "")) or True
    called = []
    orig_run = sp.run
    sp.run = lambda *a, **k: called.append(a) or None
    app = mw.ArduinoEditor()
    try:
        app._about()
        check(any(VERSION in m for k, m in shown if k == "info"), f"„O programie” pokazuje {VERSION}")
        shown.clear()
        mw.HAS_PYSERIAL, mw.is_frozen = False, (lambda: True)
        app._open_serial_monitor()
        check(any(k == "error" and "pyserial" in m for k, m in shown), "w paczce brak pyserial → komunikat")
        check(not called and not any(k == "ask" for k, _ in shown), "w paczce NIE uruchamiamy 'pip install'")
    finally:
        sp.run = orig_run
        app.destroy()


if __name__ == "__main__":
    for fn in (test_version, test_icons, test_spec_and_scripts, test_run_py, test_frozen_guard_and_about):
        print(fn.__name__)
        fn()
    print("\nFIX40 OK")
