#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX31 + FIX32:
- odczyt/zapis nie gubi polskich znaków (cp1250), BOM ani CRLF,
- zakładka z błędem odczytu nie może nadpisać pliku,
- ustawienia nie przepadają przy szybkich zapisach,
- „Tak” przy zamykaniu zakładki naprawdę zapisuje,
- przełącznik Podgląd/Edycja blokuje i odblokowuje edycję.
Uruchamiać pod X (np. xvfb-run).
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_io import decode_bytes, encode_text  # noqa: E402

PL = "// Zażółć gęślą jaźń\n"


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


def test_file_io():
    print("file_io")
    for raw, label in [
        (("// Zażółć gęślą jaźń\r\nvoid setup(){}\r\n").encode("cp1250"), "cp1250 + CRLF"),
        (("// zażółć\nvoid loop(){}\n").encode("utf-8"), "utf-8 + LF"),
        (b"\xef\xbb\xbf" + "// ąę\r\n".encode("utf-8"), "utf-8 BOM + CRLF"),
        (bytes(range(1, 256)), "dowolne bajty (latin-1)"),
    ]:
        tf = decode_bytes(raw)
        data, _ = encode_text(tf.text, tf.encoding, tf.newline, tf.bom)
        check(data == raw, f"round-trip bajt w bajt: {label} ({tf.encoding})")
    tf = decode_bytes("// ąę\n".encode("cp1250"))
    data, used = encode_text(tf.text + "// 😀\n", tf.encoding, tf.newline, tf.bom)
    check(used == "utf-8" and "😀".encode() in data, "znak spoza cp1250 → zapis w UTF-8 zamiast gubienia")


def test_settings():
    print("settings")
    from core.config import SettingsManager
    s = SettingsManager()
    s.set("theme", "A"); s.save()
    s.set("theme", "B"); s.save()
    time.sleep(s.SAVE_MIN_INTERVAL_S + 0.5)
    check(json.load(open(s.path, encoding="utf-8"))["theme"] == "B", "zaległy zapis dokończony timerem")
    s.set("theme", "C"); s.save(); s.flush()
    check(json.load(open(s.path, encoding="utf-8"))["theme"] == "C", "flush() zapisuje natychmiast")


def test_editor():
    print("editor")
    from tkinter import messagebox
    warnings = []
    messagebox.showwarning = lambda *a, **k: warnings.append(a)
    messagebox.showerror = lambda *a, **k: warnings.append(a)
    answers = []
    messagebox.askyesnocancel = lambda *a, **k: answers.pop(0)

    from ui.main_window import ArduinoEditor

    d = tempfile.mkdtemp()
    p = os.path.join(d, "sketch.ino")
    original = ("// Zażółć gęślą jaźń\r\nvoid setup(){}\r\nvoid loop(){}\r\n").encode("cp1250")
    Path(p).write_bytes(original)

    app = ArduinoEditor()
    app.settings.set("open_files_in_preview", True)
    ed = app.editor
    try:
        tid = ed.open_file_in_tab(p)
        tab = ed.tabs[tid]
        check(ed.editor.get_content().startswith("// Zażółć"), "polskie znaki z cp1250 wczytane poprawnie")
        check(tab.encoding == "cp1250" and tab.newline == "\r\n", "zapamiętane kodowanie i CRLF")

        app.save_file()
        check(Path(p).read_bytes() == original, "Ctrl+S bez edycji nie zmienia ani bajtu")

        check(ed.editor.text.cget("state") == "disabled", "domyślnie tryb podglądu (zgodnie z ustawieniem)")
        ed.toggle_edit_mode()
        check(ed.editor.text.cget("state") == "normal" and tab.editable, "Ctrl+E → tryb edycji")
        check(app.edit_mode_var.get() is True, "menu Edycja odzwierciedla tryb")
        ed.editor.text.insert("end", "// dopisek ż\n")
        app.save_file()
        raw = Path(p).read_bytes()
        check(raw.endswith("// dopisek ż\r\n".encode("cp1250")), "edycja zapisana w cp1250 z CRLF")
        ed.toggle_edit_mode()
        check(ed.editor.text.cget("state") == "disabled", "ponowne Ctrl+E → podgląd")

        app.settings.set("open_files_in_preview", False)
        q = os.path.join(d, "b.h")
        Path(q).write_text("#pragma once\n", encoding="utf-8")
        ed.open_file_in_tab(q)
        check(ed.editor.text.cget("state") == "normal", "ustawienie: pliki otwierane od razu w trybie edycji")

        # Zakładka z błędem odczytu → zapis zablokowany
        bad = os.path.join(d, "bin.ino")
        Path(bad).write_bytes(b"\x00\x01\x02binary")
        ed.open_file_in_tab(bad)
        warnings.clear()
        ok = app.save_file()
        check(ok is False and warnings and Path(bad).read_bytes() == b"\x00\x01\x02binary",
              "zakładka z błędem odczytu nie nadpisuje pliku")

        # Zamknięcie zmodyfikowanej zakładki z odpowiedzią „Tak” zapisuje plik
        r = os.path.join(d, "c.cpp")
        Path(r).write_text("int a;\n", encoding="utf-8")
        rid = ed.open_file_in_tab(r)
        ed.editor.text.insert("end", "int b;\n")
        ed.mark_modified(rid, True)
        answers.append(True)
        ed.close_tab(rid)
        check(Path(r).read_text(encoding="utf-8") == "int a;\nint b;\n", "„Tak” przy zamykaniu zakładki zapisuje zmiany")
    finally:
        app.destroy()


if __name__ == "__main__":
    test_file_io()
    test_settings()
    test_editor()
    print("FIX31/FIX32: PASS")
