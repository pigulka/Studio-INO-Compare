#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX19: regresja kolorowania składni StudioINOcompare."""

import tkinter as tk
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ui.theme import Theme
from ui.editors.code_editor import CodeEditor

CODE = """#include <Arduino.h>\nconst int LED = 13;\nvoid setup() {\n    pinMode(LED, OUTPUT); // konfiguracja\n}\nvoid loop() {\n    digitalWrite(LED, HIGH);\n    delay(1000);\n}\n"""


def main() -> int:
    root = tk.Tk()
    root.withdraw()
    editor = CodeEditor(root, Theme.THEMES["deep_black"])
    editor.pack(fill="both", expand=True)
    root.update_idletasks()
    root.update()

    editor.set_content(CODE)
    root.update_idletasks()
    root.update()

    expected = {
        "pp": "preprocessor",
        "ty": "type",
        "fn": "function",
        "cn": "constant",
        "cm": "comment",
        "nm": "number",
    }
    for tag, desc in expected.items():
        ranges = editor.text.tag_ranges(tag)
        assert ranges, f"Brak tagu {tag} ({desc})"
        assert editor.text.tag_cget(tag, "foreground"), f"Brak koloru {tag}"

    # Sprawdź ponowne wymuszenie po unieważnieniu cache.
    editor.hl.invalidate()
    editor.hl.highlight(force=True)
    assert editor.text.tag_ranges("fn"), "Funkcje zniknęły po force highlight"

    # Sprawdź zmianę motywu bez utraty tagów.
    editor.update_theme(Theme.THEMES["dark_blue"])
    root.update_idletasks()
    assert editor.text.tag_ranges("pp"), "Tagi zniknęły po zmianie motywu"

    root.destroy()
    print("FIX19 SYNTAX HIGHLIGHT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
