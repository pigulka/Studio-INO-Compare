#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX36:
- niezapisane zmiany są zapisywane PRZED kompilacją (arduino-cli widzi to, co w edytorze),
- ustawienie save_before_build=False → pytanie Zapisz / Bez zapisu / Anuluj,
- log kompilacji przez kolejkę: 5000 linii bez tysięcy zdarzeń after(),
- monitor portu pokazuje tekst bez znaku końca linii (np. „> ”),
- watchdog arduino-cli: zawieszony proces zostaje zatrzymany po limicie czasu.
Uruchamiać pod X (xvfb-run) albo normalnie na Windows.
"""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


N_LINES = 5000


class FakeCLI:
    CLI_VERSION = "test"
    seen_on_disk = None
    sketch_file = None

    def ensure_core_ready(self, fqbn):
        return True, ""

    def run_stream(self, args, on_line, timeout=600):
        FakeCLI.seen_on_disk = Path(FakeCLI.sketch_file).read_bytes()
        for i in range(N_LINES):
            on_line(f"linia kompilacji {i}")
        return 0


class FakeSerial:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.is_open = True

    @property
    def in_waiting(self):
        return len(self.chunks[0]) if self.chunks else 0

    def read(self, n):
        return self.chunks.pop(0) if self.chunks else b""

    def close(self):
        self.is_open = False


def test_watchdog():
    print("watchdog arduino-cli")
    from cli.arduino_cli import ArduinoCLIManager
    m = ArduinoCLIManager.__new__(ArduinoCLIManager)
    m.ensure_cli = lambda: sys.executable
    lines = []
    t0 = time.time()
    rc = m.run_stream(["-c", "import time; print('start', flush=True); time.sleep(60)"],
                      on_line=lines.append, timeout=2)
    dt = time.time() - t0
    check(rc == -1 and dt < 15, f"zawieszony proces zatrzymany po limicie ({dt:.1f} s)")
    check(any("limit czasu" in l for l in lines), "komunikat o przekroczeniu limitu w logu")


def test_gui():
    from tkinter import messagebox
    messagebox.showinfo = messagebox.showwarning = messagebox.showerror = lambda *a, **k: None
    answers = []
    messagebox.askyesnocancel = lambda *a, **k: answers.pop(0)

    import controllers.build_controller as bc
    bc.ArduinoCLIManager = FakeCLI
    from ui.main_window import ArduinoEditor

    d = tempfile.mkdtemp()
    proj = os.path.join(d, "Szkic")
    os.makedirs(proj)
    ino = os.path.join(proj, "Szkic.ino")
    original = "// Zażółć\r\nvoid setup(){}\r\nvoid loop(){}\r\n".encode("cp1250")
    Path(ino).write_bytes(original)
    FakeCLI.sketch_file = ino

    app = ArduinoEditor()
    app.settings.set("open_files_in_preview", False)
    app.settings.set("save_before_build", True)
    app.project_root = proj
    app._write_build_log = lambda kind, text: ""
    state = {"after_calls": 0}
    orig_after = app.after

    def counting_after(ms, func=None, *args):
        if threading.current_thread() is not threading.main_thread():
            state["after_calls"] += 1
        return orig_after(ms, func, *args)

    app.after = counting_after
    bp_orig_after = app.build_panel.after

    def bp_counting_after(ms, func=None, *args):
        if threading.current_thread() is not threading.main_thread():
            state["after_calls"] += 1
        return bp_orig_after(ms, func, *args)

    app.build_panel.after = bp_counting_after

    try:
        print("zapis przed kompilacją")
        app.open_project_file(ino)
        app.editor.editor.text.insert("end", "// zmiana ąę\n")
        app.editor.mark_modified(app.editor.current_tab, True)

        # 1) ustawienie wyłączone + „Nie” → kompilacja bez zapisu, plik bez zmian
        app.settings.set("save_before_build", False)
        answers.append(False)
        ok, saved = app._save_before_build("kompilacja")
        check(ok and not saved and Path(ino).read_bytes() == original,
              "„Nie” – kontynuacja bez zapisu, plik na dysku nietknięty")
        answers.append(None)
        ok, _ = app._save_before_build("kompilacja")
        check(not ok, "„Anuluj” – kompilacja przerwana")
        app.settings.set("save_before_build", True)

        # 2) kompilacja z automatycznym zapisem i 5000 liniami logu
        def watch():
            txt = app.build_panel.console.get("1.0", "end")
            if f"linia kompilacji {N_LINES - 1}" in txt or time.time() - state["t0"] > 20:
                state["txt"] = txt
                app.quit()
            else:
                app.after(50, watch)

        def start():
            state["t0"] = time.time()
            app.compile_current()
            app.after(50, watch)

        app.after(100, start)
        app.mainloop()
        txt = state.get("txt", "")
        expected = original + "// zmiana ąę\r\n".encode("cp1250")
        check(FakeCLI.seen_on_disk == expected,
              "arduino-cli dostał zapisaną wersję (cp1250 + CRLF zachowane)")
        check("Zapisano przed kompilacją: Szkic.ino" in txt, "log informuje o zapisie")
        check(not app.editor.tabs[app.editor.current_tab].modified, "zakładka oznaczona jako zapisana")
        check(f"linia kompilacji {N_LINES - 1}" in txt and "linia kompilacji 0" in txt,
              f"wszystkie {N_LINES} linii logu w konsoli")
        check(state["after_calls"] < 300,
              f"log przez kolejkę: {state['after_calls']} zdarzeń after() z wątku zamiast ~{N_LINES}")

        # 3) monitor portu – tekst bez końca linii
        print("monitor portu")
        sm = app.serial_monitor_tab
        sm.serial_port = FakeSerial([b"Podaj komend\xc4\x99> "])
        sm.is_connected = True
        sm.reader_running = True
        sm.pause_display = False
        t = threading.Thread(target=sm._reader_loop, daemon=True)
        st = {"t0": time.time(), "txt": ""}

        def watch2():
            st["txt"] = sm.output_text.get("1.0", "end")
            if "Podaj komendę> " in st["txt"] or time.time() - st["t0"] > 5:
                app.quit()
            else:
                app.after(50, watch2)

        app.after(50, t.start)
        app.after(100, watch2)
        app.mainloop()
        sm.reader_running = False
        check("Podaj komendę> " in st["txt"], "niepełna linia (znak zachęty) widoczna bez rozłączania")
    finally:
        app.destroy()


if __name__ == "__main__":
    test_watchdog()
    test_gui()
    print("FIX36: PASS")
