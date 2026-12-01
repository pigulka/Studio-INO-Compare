#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX34:
- baza VID:PID bez nadpisanych kluczy, mostki USB-UART z alternatywami,
- monitor portu wyświetla odebrane linie (wcześniej TypeError w after()),
- blokada równoległych operacji arduino-cli,
- upload zamyka monitor portu.
Uruchamiać pod X (xvfb-run).
"""
import ast
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


def test_board_db():
    print("board db")
    src = (ROOT / "core" / "constants.py").read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Dict):
            keys = [k.value for k in node.keys if isinstance(k, ast.Constant)]
            dups = {k for k in keys if keys.count(k) > 1}
            check(not dups, f"brak zduplikowanych kluczy w słowniku (linia {node.lineno})")
    from core.constants import BOARD_DATABASE
    ch340 = BOARD_DATABASE["1a86:7523"]
    check(ch340["fqbn"].startswith("arduino:avr") and "esp8266:esp8266:generic" in ch340["alternatives"],
          "CH340: klon Arduino jako propozycja, ESP8266/ESP32 jako alternatywy")
    check(BOARD_DATABASE["10c4:ea60"]["fqbn"] == "esp32:esp32:esp32", "CP2102: ESP32 jako propozycja")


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


def test_serial_and_busy():
    print("serial monitor + busy")
    from tkinter import messagebox
    messagebox.showinfo = messagebox.showwarning = messagebox.showerror = lambda *a, **k: None
    import threading
    from ui.main_window import ArduinoEditor

    app = ArduinoEditor()
    try:
        sm = app.serial_monitor_tab
        lines = [f"linia {i}\r\n".encode() for i in range(300)]
        sm.serial_port = FakeSerial([b"".join(lines[:150]), b"".join(lines[150:])])
        sm.is_connected = True
        sm.reader_running = True
        sm.pause_display = False
        t = threading.Thread(target=sm._reader_loop, daemon=True)
        state = {"text": "", "t0": time.time()}

        def watch():
            state["text"] = sm.output_text.get("1.0", "end")
            if "linia 299" in state["text"] or time.time() - state["t0"] > 5:
                app.quit()
            else:
                app.after(50, watch)

        app.after(50, t.start)
        app.after(100, watch)
        app.mainloop()  # after() z wątku wymaga działającej pętli zdarzeń
        sm.reader_running = False
        text = state["text"]
        check("linia 0" in text and "linia 299" in text and "Błąd odczytu" not in text,
              "monitor portu wyświetla wszystkie 300 odebranych linii")

        # upload zamyka monitor portu
        sm.serial_port = FakeSerial([])
        sm.is_connected = True
        app._select_port_dialog = lambda: "COM_TEST"
        app._validate_fqbn_before_upload = lambda port, f: f
        started = []
        orig_thread = threading.Thread

        class NoRunThread(orig_thread):
            def start(self):
                started.append(self)
        threading.Thread = NoRunThread
        try:
            app.upload_current()
        finally:
            threading.Thread = orig_thread
        check(sm.is_connected is False, "upload zamyka monitor portu przed wgraniem")
        check(app.is_build_busy() and started, "upload rezerwuje arduino-cli")

        # druga operacja w trakcie pierwszej jest odrzucana
        threading.Thread = NoRunThread
        try:
            before = len(started)
            app.compile_current()
            app.upload_current()
        finally:
            threading.Thread = orig_thread
        check(len(started) == before, "kompilacja/upload w trakcie innej operacji są blokowane")
        app._end_build()
        check(not app.is_build_busy(), "po zakończeniu blokada jest zwalniana")
    finally:
        app.destroy()


if __name__ == "__main__":
    test_board_db()
    test_serial_and_busy()
    print("FIX34: PASS")
