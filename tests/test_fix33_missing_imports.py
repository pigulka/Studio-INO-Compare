#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX33: funkcje, które po podziale monolitu rzucały NameError.
1) statycznie: brak niezdefiniowanych nazw (ruff F821 / pyflakes), jeśli narzędzie jest dostępne,
2) dynamicznie: wywołanie naprawionych funkcji w działającej aplikacji (xvfb-run).
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


def static_check():
    print("static")
    ruff = shutil.which("ruff")
    if ruff:
        r = subprocess.run([ruff, "check", "--select", "F821,F601,E9", "--no-cache", str(ROOT)],
                           capture_output=True, text=True)
        check(r.returncode == 0, "ruff F821/F601/E9: brak błędów\n" + r.stdout)
        return
    try:
        from pyflakes.api import checkRecursive  # type: ignore
        from pyflakes.reporter import Reporter  # type: ignore
        import io
        out = io.StringIO()
        checkRecursive([str(ROOT)], Reporter(out, out))
        undefined = [l for l in out.getvalue().splitlines() if "undefined name" in l]
        check(not undefined, "pyflakes: brak niezdefiniowanych nazw\n" + "\n".join(undefined))
    except ImportError:
        print("  SKIP: brak ruff/pyflakes (pip install ruff)")


def dynamic_check():
    print("dynamic")
    import tkinter as tk
    from tkinter import messagebox
    shown = []
    for name in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))

    from core.utils import strip_ansi
    check(strip_ansi("\x1b[31mRED\x1b[0m") == "RED", "strip_ansi usuwa kody ANSI")

    import ui.main_window as mw
    opened = []
    import ui.mixins.logs_mixin as _lm
    _lm._safe_open_path = lambda p: opened.append(p)

    app = mw.ArduinoEditor()
    try:
        app.editor.editor.text.configure(state="normal")
        app.editor.set_content("void setup(){}\nvoid loop(){}\n")
        shown.clear()
        app._validate()
        check(shown, "Sprawdź składnię pokazuje wynik walidacji")

        app._open_logs_folder()
        check(opened or shown, "Otwórz folder logów nie rzuca NameError")

        shown.clear()
        app._open_network_test_window()
        dialogs = [w for w in app.winfo_children() if w.__class__.__name__ == "NetworkTestDialog"]
        check(dialogs and not shown, "okno testu sieci otwiera się")
        for d in dialogs:
            d.destroy()

        def pick_first():
            for w in app.winfo_children():
                if isinstance(w, tk.Toplevel):
                    for lb in [c for c in w.winfo_children() if isinstance(c, tk.Listbox)]:
                        lb.selection_clear(0, 'end'); lb.selection_set(1)
                    for fr in w.winfo_children():
                        for b in fr.winfo_children():
                            if isinstance(b, tk.Button) and "OK" in str(b.cget("text")):
                                b.invoke()
                                return
        app.after(300, pick_first)
        fqbn = app._select_fqbn_dialog("esp32:esp32:esp32")
        check(fqbn == "esp32:esp32:esp32s2", f"wybór FQBN zwraca wybraną płytkę ({fqbn})")
        check(app.grab_current() is None, "po wyborze FQBN nic nie blokuje aplikacji")
    finally:
        app.destroy()


if __name__ == "__main__":
    static_check()
    dynamic_check()
    print("FIX33: PASS")
