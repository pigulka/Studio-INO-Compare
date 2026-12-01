#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX30: przy wczytaniu projektu automatycznie otwieramy tylko główny .ino."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ui.main_window import ArduinoEditor


class FakeEditor:
    def __init__(self):
        self.opened = []

    def open_file_in_tab(self, path):
        p = os.path.normpath(path)
        if p not in self.opened:
            self.opened.append(p)
        return str(self.opened.index(p) + 1)


class FakeNotebook:
    def __init__(self):
        self.selected = None

    def select(self, idx):
        self.selected = idx


class FakeApp:
    _open_project_main_ino = ArduinoEditor._open_project_main_ino

    def __init__(self):
        self.editor = FakeEditor()
        self.notebook = FakeNotebook()
        self.current_file = None


def test_only_main_ino_is_auto_opened():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        main = root / "Main.ino"
        main.write_text("void setup(){}\nvoid loop(){}\n", encoding="utf-8")
        (root / "a.h").write_text("#pragma once\n", encoding="utf-8")
        (root / "b.cpp").write_text("int x=1;\n", encoding="utf-8")
        (root / "second.ino").write_text("// helper sketch\n", encoding="utf-8")

        app = FakeApp()
        count = app._open_project_main_ino(str(main))

        assert count == 1
        assert [Path(x).name for x in app.editor.opened] == ["Main.ino"]
        assert Path(app.current_file).name == "Main.ino"
        assert app.notebook.selected == 0


def test_fix29_mass_open_is_gone():
    # FIX29 (otwieranie wszystkich plików naraz) zastąpione przez FIX30
    assert hasattr(ArduinoEditor, "_open_project_main_ino")
    assert not hasattr(ArduinoEditor, "_open_project_tabs")


def test_header_and_cpp_extensions_remain_supported_by_project_panel():
    # Panel projektu ma nadal pokazywać źródła/nagłówki po lewej.
    exts = (".ino", ".h", ".hpp", ".cpp", ".c", ".json", ".txt", ".md")
    src = Path(ROOT / "ui" / "panels" / "project_files.py").read_text(encoding="utf-8")
    for ext in exts:
        assert repr(ext) in src or f'"{ext}"' in src


if __name__ == "__main__":
    test_only_main_ino_is_auto_opened()
    test_header_and_cpp_extensions_remain_supported_by_project_panel()
    test_fix29_mass_open_is_gone()
    print("FIX30 PASS")
