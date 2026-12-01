#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX39 – kompilacja i upload po refaktoryzacji:
- core/build_pipeline.py działa bez GUI (testy z udawanym arduino-cli),
- BuildController.upload(): sukces, błąd kompilacji, błąd uploadu (w tym ESP32),
  wyjątek w CLI, zwolnienie blokady, zamknięcie monitora portu,
- po awarii nie zostaje „zawieszony” pasek postępu.
Uruchamiać pod X (xvfb-run) albo normalnie na Windows.
"""
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


class FakeCLI:
    """Udaje ArduinoCLIManager. Scenariusz ustawiany na poziomie klasy."""
    CLI_VERSION = "fake"
    compile_lines = ["Sketch uses 100 bytes", "warning: unused variable 'x'"]
    compile_code = 0
    upload_lines = ["Uploading...", "Writing at 0x0000", "success"]
    upload_code = 0
    boot_raises = False
    stream_raises = False
    calls = []

    def ensure_core_ready(self, fqbn):
        if FakeCLI.boot_raises:
            raise RuntimeError("brak sieci")
        return True, "core ok"

    def run_stream(self, args, on_line, timeout=600):
        FakeCLI.calls.append((list(args), timeout))
        if FakeCLI.stream_raises:
            raise RuntimeError("cli padło")
        if args[0] == "compile":
            for l in FakeCLI.compile_lines:
                on_line(l)
            return FakeCLI.compile_code
        for l in FakeCLI.upload_lines:
            on_line(l)
        return FakeCLI.upload_code

    @classmethod
    def reset(cls):
        cls.compile_lines = ["Sketch uses 100 bytes", "warning: unused variable 'x'"]
        cls.compile_code = 0
        cls.upload_lines = ["Uploading...", "Writing at 0x0000", "success"]
        cls.upload_code = 0
        cls.boot_raises = cls.stream_raises = False
        cls.calls = []


def test_pipeline_headless():
    from core import build_pipeline as bp
    FakeCLI.reset()
    out = []
    r = bp.run_compile(FakeCLI(), "esp32:esp32:esp32", "/tmp/s", out.append)
    check(r.ok and r.warnings == 1 and r.errors == 0, "compile OK: licznik ostrzeżeń")
    check("⚠️ warning: unused variable 'x'" in out, "ostrzeżenie oznaczone emoji")
    check(FakeCLI.calls[0][0][:3] == ["compile", "--fqbn", "esp32:esp32:esp32"], "argumenty compile")

    FakeCLI.reset(); FakeCLI.compile_code = 1
    FakeCLI.compile_lines = ["sketch.ino:3:1: error: 'foo' was not declared in this scope",
                             "fatal error: Foo.h: No such file or directory"]
    out = []
    r = bp.run_compile(FakeCLI(), "f", "t", out.append)
    check((not r.ok) and r.errors == 2, "compile błąd: dwa błędy kodu")
    check(any(l.startswith("💀") for l in out) and any(l.startswith("❌") for l in out), "fatal error i error oznaczone")
    check(r.failure_kind != "" and r.failure_label != "", "klasyfikacja przyczyny")

    FakeCLI.reset(); FakeCLI.boot_raises = True
    out = []
    r = bp.run_compile(FakeCLI(), "f", "t", out.append)
    check(r.ok and (not r.bootstrap_ok) and "Błąd bootstrapu" in r.bootstrap_diag, "błąd bootstrapu nie przerywa kompilacji")

    FakeCLI.reset(); FakeCLI.upload_lines = ["Uploading", "avrdude: error: stk500 not in sync", "Upload failed"]
    FakeCLI.upload_code = 1
    out = []
    u = bp.run_upload(FakeCLI(), "arduino:avr:uno", "COM3", "t", out.append)
    args, timeout = FakeCLI.calls[-1]
    check(args[:3] == ["upload", "-p", "COM3"] and timeout == 900, "argumenty upload: -p COM3, limit 900 s")
    check((not u.ok) and u.errors == 2, "upload: licznik błędów")
    check(bp.is_esp32_chip_mismatch(["A fatal error occurred: This chip is ESP32-S3, not ESP32. Wrong --chip"]),
          "wykrycie niezgodności ESP32")
    check(not bp.is_esp32_chip_mismatch(["ok"]), "brak fałszywego alarmu ESP32")
    log = bp.compose_log(["H"], ["c1"], ["u1"], ["S"])
    check(log.index("=== KOMPILACJA ===") < log.index("=== UPLOAD ===") < log.index("S"), "kolejność sekcji logu")


def run_until(app, cond, timeout=15):
    st = {"t0": time.time(), "ok": False}

    def poll():
        if cond():
            st["ok"] = True
            app.quit()
        elif time.time() - st["t0"] > timeout:
            app.quit()
        else:
            app.after(40, poll)

    app.after(40, poll)
    app.mainloop()
    return st["ok"]


def test_controller_upload():
    from tkinter import messagebox
    messagebox.showinfo = messagebox.showwarning = messagebox.showerror = lambda *a, **k: None
    import controllers.build_controller as bc
    bc.ArduinoCLIManager = FakeCLI
    from ui.main_window import ArduinoEditor

    proj = tempfile.mkdtemp()
    app = ArduinoEditor()
    logs, mismatch, ai_calls = [], [], []
    app.project_root = proj
    app._get_sketch_target = lambda: proj
    app._select_port_dialog = lambda: "COM9"
    app._validate_fqbn_before_upload = lambda port, fqbn: fqbn
    app._write_build_log = lambda kind, text: (logs.append((kind, text)) or "")
    app._handle_esp32_mismatch = lambda port, text: mismatch.append(port)
    app._auto_send_compile_log_to_ai = lambda kind="x": ai_calls.append(kind)
    app.settings.set("default_fqbn", "esp32:esp32:esp32")

    def console():
        return app.build_panel.console.get("1.0", "end")

    def idle():
        return not app.is_build_busy()

    try:
        print("upload: sukces")
        FakeCLI.reset(); logs.clear()
        app.upload_current()
        check(run_until(app, lambda: "UPLOAD UDANY" in console() and idle()), "upload zakończony i blokada zwolniona")
        kinds = [c[0][0] for c in FakeCLI.calls]
        check(kinds == ["compile", "upload"], "kolejność: compile → upload")
        check(FakeCLI.calls[1][0][1:3] == ["-p", "COM9"], "port z dialogu przekazany do CLI")
        check([k for k, _ in logs] == ["upload_success"], "zapisany log upload_success")
        check("=== KOMPILACJA ===" in logs[0][1] and "=== UPLOAD ===" in logs[0][1], "log zawiera obie sekcje")
        check(app.settings.get("last_port") == "COM9", "zapamiętany ostatni port")

        print("upload: błąd kompilacji")
        FakeCLI.reset(); logs.clear(); ai_calls.clear()
        FakeCLI.compile_code = 1
        FakeCLI.compile_lines = ["x.ino:1:1: error: boom"]
        app.upload_current()
        check(run_until(app, lambda: "KOMPILACJA NIEUDANA" in console() and idle()), "komunikat i zwolniona blokada")
        check([c[0][0] for c in FakeCLI.calls] == ["compile"], "upload NIE uruchomiony po błędzie kompilacji")
        check([k for k, _ in logs] == ["compile_failed"] and ai_calls == ["compile_failed"], "log + wysłanie do AI")

        print("upload: błąd uploadu ESP32")
        FakeCLI.reset(); logs.clear(); mismatch.clear(); ai_calls.clear()
        FakeCLI.upload_code = 2
        FakeCLI.upload_lines = ["A fatal error occurred: This chip is ESP32-S3, not ESP32."]
        app.upload_current()
        check(run_until(app, lambda: "UPLOAD NIEUDANY" in console() and idle()), "upload nieudany, blokada zwolniona")
        check(run_until(app, lambda: bool(mismatch), 3) and mismatch == ["COM9"], "uruchomiona obsługa niezgodności ESP32")
        check([k for k, _ in logs] == ["upload_failed"] and not ai_calls, "log upload_failed, bez auto-AI przy ESP32")

        print("upload: wyjątek w CLI")
        FakeCLI.reset(); logs.clear()
        FakeCLI.stream_raises = True
        app.upload_current()
        check(run_until(app, lambda: "BŁĄD WYKONANIA UPLOADU" in console() and idle()), "awaria pokazana, blokada zwolniona")
        check("cli padło" in console(), "treść błędu widoczna w logu")

        print("upload: monitor portu i blokada równoległa")
        FakeCLI.reset(); logs.clear()

        class SM:
            is_connected = True
            closed = False

            def _disconnect(self):
                SM.closed = True
                SM.is_connected = False
        app.serial_monitor_tab = SM()
        app.upload_current()
        check(run_until(app, lambda: "UPLOAD UDANY" in console() and idle()), "upload po zamknięciu monitora")
        check(SM.closed, "monitor portu zamknięty przed uploadem")
        check("Zamknięto monitor portu" in console(), "informacja w logu")
        app._begin_build("kompilacja")
        calls_before = len(FakeCLI.calls)
        app.upload_current()
        app.update()
        check(len(FakeCLI.calls) == calls_before, "drugi upload w trakcie operacji odrzucony")
        app._end_build()

        print("kompilacja: błąd infrastruktury")
        FakeCLI.reset(); logs.clear()
        FakeCLI.compile_code = 1
        FakeCLI.compile_lines = ["Error: timeout while downloading index.tar.bz2 context deadline exceeded"]
        app.compile_current()
        check(run_until(app, lambda: "KOMPILACJA NIEUDANA" in console() and idle()), "kompilacja nieudana")
        check([k for k, _ in logs] == ["compile_failed"], "log compile_failed")
    finally:
        app.destroy()


def test_structure():
    import ast
    seen = {}
    files = [ROOT / "ui" / "main_window.py"] + sorted((ROOT / "ui" / "mixins").glob("*_mixin.py"))
    for f in files:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
            for m in [n for n in cls.body if isinstance(n, ast.FunctionDef)]:
                seen.setdefault(m.name, []).append(f.name)
    dup = {k: v for k, v in seen.items() if len(v) > 1 and not k.startswith("__")}
    check(not dup, f"żadna metoda nie jest zdublowana między main_window i mixinami {dup}")
    n_main = len((ROOT / "ui" / "main_window.py").read_text(encoding="utf-8").splitlines())
    check(n_main < 1600, f"main_window.py ma {n_main} linii (było 3539)")
    from ui.main_window import ArduinoEditor
    for name in ("upload_current", "compile_current", "_select_port_dialog", "save_file", "show_view",
                 "_apply_theme", "_write_build_log", "_auto_send_compile_log_to_ai"):
        check(hasattr(ArduinoEditor, name), f"ArduinoEditor.{name} dostępna przez mixiny")
    check("upload" in dir(__import__("controllers.build_controller", fromlist=["x"]).BuildController),
          "BuildController.upload istnieje")


if __name__ == "__main__":
    test_structure()
    test_pipeline_headless()
    test_controller_upload()
    print("\nFIX39 (pipeline): PASS")
