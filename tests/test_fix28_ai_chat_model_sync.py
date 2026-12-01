#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX28: AI Chat model selector follows ONLINE/LOCAL provider."""
import sys
import tkinter as tk
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import ui.panels.ai_build_assistant as mod
THEME={"bg":"#111","bg2":"#151515","fg":"#ddd","edit_bg":"#222","accent":"#4af","ok":"#6c6","warn":"#fa4","error":"#f55","btn_bg":"#333"}

def root():
    r=tk.Tk(); r.withdraw(); return r

def test_online_without_ollama_shows_openai_model():
    old=mod.get_ollama_models; mod.get_ollama_models=lambda base: []
    try:
        r=root(); settings={"ai_provider":"ONLINE","openai_model":"gpt-5.4-mini","ollama_model":"llama3.2","ollama_url":"http://127.0.0.1:11434/api/generate"}
        p=mod.AIChatTab(r,THEME,settings); r.update_idletasks()
        assert p._provider.get()=="ONLINE"
        assert p._model_var.get()=="gpt-5.4-mini", p._model_var.get()
        vals=tuple(p._local_model_combo.cget("values"))
        assert "gpt-5.4-mini" in vals and "llama3.2" not in vals, vals
        assert "gpt-5.4-mini" in p._model_lbl.cget("text")
        p.destroy(); r.destroy()
    finally: mod.get_ollama_models=old

def test_provider_switch_updates_model_selector():
    old=mod.get_ollama_models; mod.get_ollama_models=lambda base:["llama3.2","qwen2.5-coder"]
    try:
        r=root(); settings={"ai_provider":"ONLINE","openai_model":"gpt-5.4-mini","ollama_model":"llama3.2","ollama_url":"http://127.0.0.1:11434/api/generate"}
        p=mod.AIChatTab(r,THEME,settings); r.update_idletasks()
        p._provider.set("LOCAL"); p._on_provider_change(); r.update_idletasks()
        assert p._model_var.get()=="llama3.2"
        assert "qwen2.5-coder" in tuple(p._local_model_combo.cget("values"))
        p._provider.set("ONLINE"); p._on_provider_change(); r.update_idletasks()
        assert p._model_var.get()=="gpt-5.4-mini"
        p.destroy(); r.destroy()
    finally: mod.get_ollama_models=old

if __name__=="__main__":
    test_online_without_ollama_shows_openai_model(); test_provider_switch_updates_model_selector(); print("FIX28 PASS")
