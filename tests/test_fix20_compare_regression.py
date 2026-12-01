#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX20: regresja Compare/Diff StudioINOcompare."""

import os
import sys
import time
import tkinter as tk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ui.theme import Theme
from ui.panels.diff_view import DiffView, DiffWorker


def wait_for(predicate, root=None, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if root is not None:
            root.update_idletasks()
            root.update()
        value = predicate()
        if value:
            return value
        time.sleep(0.01)
    raise AssertionError("Timeout oczekiwania na wynik")


def test_worker_basic():
    w = DiffWorker()
    w.start(["A", "B", "C"], ["A", "BX", "C", "D"])
    res = wait_for(w.get)
    assert res["status"] == "done"
    assert res["t1"] == ["eq", "mod", "eq", "empty"], res["t1"]
    assert res["t2"] == ["eq", "mod", "eq", "add"], res["t2"]
    assert 0.0 <= res["ratio"] <= 1.0


def test_latest_job_wins():
    w = DiffWorker()
    # Pierwsze zadanie jest celowo duże, drugie ma być wynikiem obowiązującym.
    old_left = [f"OLD-{i}" for i in range(12000)]
    old_right = [f"OLDX-{i}" for i in range(12000)]
    w.start(old_left, old_right)
    w.start(["NEW"], ["NEW", "ONLY-RIGHT"])
    res = wait_for(w.get, timeout=5.0)
    assert res["status"] == "done"
    assert res["s1"] == ["NEW", ""], res["s1"]
    assert res["s2"] == ["NEW", "ONLY-RIGHT"], res["s2"]


def test_diff_view_gui():
    root = tk.Tk()
    root.withdraw()
    view = DiffView(root, Theme.THEMES["deep_black"])
    view.pack(fill="both", expand=True)
    root.geometry("900x600")
    root.update_idletasks()
    root.update()

    # Pusty plik po lewej musi być poprawnie porównywalny.
    view.compare("", "line1\nline2\n", "empty.ino", "right.ino")
    wait_for(lambda: "Podobieństwo" in view.status.cget("text"), root)
    right = view.text2.get("1.0", "end-1c")
    left = view.text1.get("1.0", "end-1c")
    assert "line1" in right and "line2" in right
    assert left.strip() == ""
    assert "Dodane: 2" in view.stats.get("1.0", "end-1c")

    # Pełny diff + funkcje + setup/loop.
    c1 = """void setup() {\n  pinMode(13, OUTPUT);\n}\nvoid loop() {\n  delay(100);\n}\nvoid foo() {\n  int a = 1;\n}\n"""
    c2 = """void setup() {\n  pinMode(12, OUTPUT);\n}\nvoid loop() {\n  delay(200);\n}\nvoid foo() {\n  int a = 2;\n}\n"""
    view.compare(c1, c2, "left.ino", "right.ino")
    wait_for(lambda: "Podobieństwo" in view.status.cget("text"), root)
    assert view.list1.size() >= 3
    assert view.list2.size() >= 3

    # Zaznaczenie funkcji po lewej synchronizuje tę samą nazwę po prawej.
    names1 = [view.list1.get(i) for i in range(view.list1.size())]
    foo_i = names1.index("foo()")
    view.list1.selection_set(foo_i)
    view._on_func_sel(1)
    sel2 = view.list2.curselection()
    assert sel2 and view.list2.get(sel2[0]) == "foo()"

    view._cmp_funcs()
    wait_for(lambda: "Podobieństwo" in view.status.cget("text"), root)
    assert "Funkcja: foo" in view.hdr1.cget("text")
    assert "Funkcja: foo" in view.hdr2.cget("text")

    view._cmp_setup()
    wait_for(lambda: "Podobieństwo" in view.status.cget("text"), root)
    assert "setup()" in view.hdr1.cget("text")

    view._cmp_loop()
    wait_for(lambda: "Podobieństwo" in view.status.cget("text"), root)
    assert "loop()" in view.hdr1.cget("text")

    # Synchronizacja przewijania na dłuższym diffie.
    lines1 = "\n".join(f"left {i}" for i in range(250))
    lines2 = "\n".join(f"right {i}" for i in range(250))
    view.compare(lines1, lines2, "long1.ino", "long2.ino")
    wait_for(lambda: "Podobieństwo" in view.status.cget("text"), root)
    view._sync_scroll("moveto", 0.65)
    root.update_idletasks()
    y1 = view.text1.yview()[0]
    y2 = view.text2.yview()[0]
    assert abs(y1 - y2) < 0.01, (y1, y2)

    root.destroy()


def main():
    test_worker_basic()
    test_latest_job_wins()
    test_diff_view_gui()
    print("FIX20 COMPARE/DIFF REGRESSION: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
