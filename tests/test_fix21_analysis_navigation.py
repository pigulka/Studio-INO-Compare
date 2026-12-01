#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX21 regression: analysis, validation and source navigation."""
from __future__ import annotations

import tkinter as tk

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from analyzers.advanced_validator import AdvancedValidator
from models.dataclasses import FunctionInfo
from ui.panels.analysis_panel import AnalysisPanel
from ui.theme import Theme
from ui.widgets.function_view import FunctionView


class DummySettings:
    def __init__(self):
        self.data = {
            "platform": "AVR",
            "default_fqbn": "arduino:avr:uno",
        }

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


def assert_true(cond, msg):
    if not cond:
        raise AssertionError(msg)


def main() -> int:
    # 1) Advanced validator must not report ordinary setup/loop as recursion.
    clean = """#define LED 13
void setup() {
  pinMode(LED, OUTPUT);
}
void loop() {
  digitalWrite(LED, HIGH);
  delay(10);
}
"""
    av = AdvancedValidator()
    av.validate(clean, "AVR")
    messages = [x.message for x in av.errors + av.warnings]
    assert_true(not any("rekurencyjna" in m for m in messages),
                f"false recursion warning: {messages}")
    assert_true(not any("sprzeczne pinMode" in m or "używany w trybie" in m for m in messages),
                f"false pin conflict warning: {messages}")

    # 2) Real recursion and real conflicting pinMode must still be detected.
    bad = """void recurse() {
  recurse();
}
void setup() {
  pinMode(13, OUTPUT);
  pinMode(13, INPUT);
}
void loop() {
  delay(10);
}
"""
    av.validate(bad, "AVR")
    messages = [x.message for x in av.errors + av.warnings]
    assert_true(any("recurse" in m and "rekurencyjna" in m for m in messages),
                f"real recursion not detected: {messages}")
    assert_true(any("sprzeczne pinMode" in m for m in messages),
                f"real pinMode conflict not detected: {messages}")

    # 3) UI analysis trees and double-click navigation.
    root = tk.Tk()
    root.withdraw()
    try:
        panel = AnalysisPanel(root, Theme.get(), DummySettings())
        panel.pack(fill="both", expand=True)
        panel.analyze(clean)
        root.update_idletasks()

        funcs = panel.func_tree.get_children()
        assert_true(len(funcs) >= 2, "functions not populated")

        jumped: list[int] = []
        panel.goto_cb = jumped.append
        panel.func_tree.selection_set(funcs[0])
        panel._on_func(None)
        assert_true(jumped and jumped[-1] == 2, f"function jump wrong: {jumped}")

        # Invalid/non-source line values must never crash navigation.
        panel._goto_value("-")
        panel._goto_value(0)
        panel._goto_value(None)
        assert_true(jumped[-1] == 2, f"invalid line changed navigation: {jumped}")

        # Advanced results remain navigable.
        panel._code = bad
        panel._run_advanced_validation()
        root.update_idletasks()
        adv = panel.advanced_warn_tree.get_children()
        assert_true(bool(adv), "advanced warnings not populated")
        chosen = None
        for item in adv:
            vals = panel.advanced_warn_tree.item(item).get("values", ())
            if vals and int(vals[0]) > 0:
                chosen = item
                break
        assert_true(chosen is not None, "no navigable advanced warning")
        expected = int(panel.advanced_warn_tree.item(chosen)["values"][0])
        panel.advanced_warn_tree.selection_set(chosen)
        panel._on_advanced_warning(None)
        assert_true(jumped[-1] == expected, f"advanced jump wrong: {jumped[-1]} != {expected}")

        # 4) setup()/loop() view: first KeyRelease must not fail due after_cancel('').
        fv = FunctionView(root, Theme.get(), "setup")
        fv.pack(fill="both", expand=True)
        fv.set_function(FunctionInfo(
            name="setup", return_type="void", parameters="",
            start_line=2, end_line=4,
            body="void setup() {\n  pinMode(13, OUTPUT);\n}",
        ))
        root.update_idletasks()
        fv._on_key(None)
        assert_true(bool(getattr(fv, "_hl_job", None)), "highlight job not scheduled")

    finally:
        root.destroy()

    print("FIX21 PASS: analysis/navigation/advanced validator/function view")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
