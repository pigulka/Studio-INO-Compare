#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX27: Ollama is optional; AI Chat must fall back to ONLINE safely."""
import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ui.panels.ai_build_assistant as mod

THEME = {
    "bg": "#111111", "bg2": "#151515", "fg": "#dddddd",
    "edit_bg": "#222222", "accent": "#44aaff", "ok": "#66cc66",
    "warn": "#ffaa44", "error": "#ff5555", "btn_bg": "#333333",
}


def make_root():
    r = tk.Tk()
    r.withdraw()
    return r


def test_no_ollama_switches_local_to_online():
    old = mod.get_ollama_models
    mod.get_ollama_models = lambda base: []
    try:
        root = make_root()
        settings = {
            "ai_provider": "LOCAL",
            "ollama_url": "http://127.0.0.1:11434/api/generate",
            "ollama_model": "llama3.2",
            "ai_chat_memory_limit": 20,
        }
        panel = mod.AIChatTab(root, THEME, settings)
        root.update_idletasks()
        assert panel._provider.get() == "ONLINE", panel._provider.get()
        assert panel._local_available is False
        assert str(panel._local_model_combo.cget("state")) == "readonly"
        assert panel._model_var.get() == settings.get("openai_model", "gpt-5.4-mini")
        assert "gpt-5.4-mini" in tuple(panel._local_model_combo.cget("values"))
        assert settings["ai_provider"] == "ONLINE"
        panel.destroy(); root.destroy()
    finally:
        mod.get_ollama_models = old


def test_ollama_present_keeps_local():
    old = mod.get_ollama_models
    mod.get_ollama_models = lambda base: ["llama3.2", "qwen2.5-coder"]
    try:
        root = make_root()
        settings = {
            "ai_provider": "LOCAL",
            "ollama_url": "http://127.0.0.1:11434/api/generate",
            "ollama_model": "llama3.2",
            "ai_chat_memory_limit": 20,
        }
        panel = mod.AIChatTab(root, THEME, settings)
        root.update_idletasks()
        assert panel._provider.get() == "LOCAL"
        assert panel._local_available is True
        assert str(panel._local_model_combo.cget("state")) == "readonly"
        vals = tuple(panel._local_model_combo.cget("values"))
        assert "llama3.2" in vals
        panel.destroy(); root.destroy()
    finally:
        mod.get_ollama_models = old


if __name__ == "__main__":
    test_no_ollama_switches_local_to_online()
    test_ollama_present_keeps_local()
    print("FIX27 PASS")
