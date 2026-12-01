#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX35: nowy interfejs (motyw graphite, nowy układ).
- migracja starego motywu deep_black → graphite,
- zgodność dawnego API notebooka (select(4) → panel Kompilacja itd.),
- pasek aktywności, ukrywanie paneli, przełączanie motywu,
- pasek stanu w kolorze trybu edycji, pusta zakładka „Nowy” znika po otwarciu pliku.
Uruchamiać pod X (xvfb-run) albo normalnie na Windows.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


def main():
    from core.config import Config
    Config.SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    if Config.SETTINGS_FILE.exists():
        data = json.loads(Config.SETTINGS_FILE.read_text(encoding="utf-8"))
    data.update({"theme": "deep_black", "ui_revision": 0})
    Config.SETTINGS_FILE.write_text(json.dumps(data), encoding="utf-8")

    from ui.main_window import ArduinoEditor
    from ui.theme import Theme

    app = ArduinoEditor()
    try:
        app.update()
        check(app.theme["name"] == "graphite" and app.settings.get("theme") == "graphite",
              "stary motyw deep_black zmigrowany na graphite")

        nb = app.notebook
        check(nb.index("end") == 9, "router widoków ma 9 dawnych zakładek")
        nb.select(4)
        app.update()
        check(app.bottom_panel.current == "build", "select(4) pokazuje Kompilację w panelu dolnym")
        nb.select(3)
        check(nb.current_center == "diff" and app.rail.buttons["diff"].active,
              "select(3) pokazuje Porównanie i podświetla pasek aktywności")
        for i in range(nb.index("end")):
            if "💬 AI Chat" in nb.tab(i, "text"):
                nb.select(i)
        check(nb.current_center == "ai_chat", "wyszukiwanie zakładki po tekście działa jak w ttk.Notebook")
        nb.select(app.openai_panel)
        check(nb.current_center == "ai_online", "select(widget) wybiera widok zawierający widget")
        nb.select(0)

        vis = app._pane_visible(app.hpane, app.sidebar)
        app.toggle_sidebar()
        check(app._pane_visible(app.hpane, app.sidebar) != vis, "przycisk ukrywa/pokazuje panel plików")
        app.toggle_sidebar()

        app.toggle_theme()
        check(app.theme["name"] == "graphite_light", "przełączenie na jasny motyw")
        app.toggle_theme()
        check(app.theme["name"] == "graphite", "powrót do ciemnego motywu")

        d = tempfile.mkdtemp()
        p = os.path.join(d, "a.ino")
        Path(p).write_text("void setup(){}\nvoid loop(){}\n", encoding="utf-8")
        before = [t for t in app.editor.tabs.values() if not t.path]
        app.open_project_file(p)
        app.update()
        check(before and not [t for t in app.editor.tabs.values() if not t.path],
              "pusta zakładka „Nowy” zamknięta po otwarciu pliku")

        app.editor.set_edit_mode(True)
        check(app.statusbar.cget("bg").lower() == app.theme["edit_mode"].lower(),
              "pasek stanu w kolorze trybu edycji")
        app.editor.set_edit_mode(False)
        check(app.statusbar.cget("bg").lower() == app.theme["status_bg"].lower(),
              "pasek stanu neutralny w podglądzie")

        check(app._begin_build("test") and not app.header.buttons["compile"]._enabled,
              "przyciski Kompiluj/Wgraj wyłączone w trakcie operacji")
        app._end_build()
        check(app.header.buttons["upload"]._enabled, "przyciski wracają po zakończeniu")
        check(Theme.THEMES["deep_black"]["name"] == "graphite", "stare nazwy motywów działają jako aliasy")
    finally:
        app.destroy()


if __name__ == "__main__":
    main()
    print("FIX35: PASS")
