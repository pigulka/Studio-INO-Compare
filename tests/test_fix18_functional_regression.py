#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX18 - headless functional regression smoke tests for StudioINOcompare."""
import os
import sys
import time
import tempfile
from pathlib import Path

# Isolate user config/history before importing application modules.
_tmp_home = tempfile.TemporaryDirectory(prefix="studioino_fix18_")
os.environ["HOME"] = _tmp_home.name
os.environ["USERPROFILE"] = _tmp_home.name
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.ai.ai_router import AIRouter
from core.ai.chat_memory import ChatMemory
from ui.main_window import ArduinoEditor

SAMPLE_A = """#define LED 13
int counter = 0;
void setup() {
  pinMode(LED, OUTPUT);
}
void loop() {
  digitalWrite(LED, HIGH);
  delay(100);
}
"""
SAMPLE_B = """#define LED 13
int counter = 1;
void setup() {
  pinMode(LED, OUTPUT);
}
void loop() {
  digitalWrite(LED, LOW);
  delay(200);
}
"""

def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print(f"PASS: {msg}")

app = ArduinoEditor()
app.withdraw()
app.update_idletasks()

try:
    check(app.title().startswith("StudioINOcompare"), "branding/title")

    tabs = [app.notebook.tab(i, "text") for i in range(app.notebook.index("end"))]
    for expected in ("📝 Edytor", "⚖️ Porównanie", "🛠️ Kompilacja", "🤖 AI (Online)", "🤖 AI (Local)", "💬 AI Chat"):
        check(expected in tabs, f"tab present: {expected}")

    # Editor + binding + delayed highlighting scheduling.
    app.editor.editor.set_content(SAMPLE_A)
    app._bind_editor_events()
    app.editor.editor._hl_job = None
    app.editor.editor._on_key()
    check(app.editor.editor._hl_job is not None, "editor key event schedules syntax highlight")

    # Analysis path.
    app.analysis.analyze(SAMPLE_A)
    names = [app.analysis.func_tree.item(i, "values")[1] for i in app.analysis.func_tree.get_children()]
    check("setup" in names and "loop" in names, "analysis detects setup()/loop()")

    # Diff path (threaded worker + Tk after callback).
    app.diff_view.compare(SAMPLE_A, SAMPLE_B, "A.ino", "B.ino")
    deadline = time.time() + 3.0
    while time.time() < deadline:
        app.update()
        status = app.diff_view.status.cget("text")
        if str(status).startswith("✓ Podobieństwo:"):
            break
        time.sleep(0.02)
    check(str(app.diff_view.status.cget("text")).startswith("✓ Podobieństwo:"), "diff worker completes")
    stats = app.diff_view.stats.get("1.0", "end-1c")
    check("Zmienione" in stats, "diff statistics rendered")

    # Chat memory per-provider, persisted on disk.
    mem = ChatMemory({"ai_chat_memory_limit": 20, "ai_chat_save_online": True})
    mem.save("LOCAL", [{"role":"user", "content":"local-u"}, {"role":"assistant", "content":"local-a"}])
    mem.save("ONLINE", [{"role":"user", "content":"online-u"}])
    check(len(mem.load("LOCAL")) == 2, "LOCAL chat memory save/load")
    check(len(mem.load("ONLINE")) == 1, "ONLINE chat memory save/load")
    check(mem._file_path("LOCAL") != mem._file_path("ONLINE"), "provider chat histories isolated")

    # Router guard should fail cleanly without network.
    bad = AIRouter({}).send("x", provider="INVALID")
    check((not bad.ok) and "Nieznany provider" in bad.error, "AI router rejects unknown provider safely")

    # Build->AI callback wiring exists.
    check(getattr(app.build_panel, "ai_assistant", None) is app.ai_chat_tab, "build panel connected to AI Chat")

    print("RESULT: FIX18 FUNCTIONAL REGRESSION = PASS")
finally:
    try:
        app.destroy()
    except Exception:
        pass
    _tmp_home.cleanup()
