#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.widgets.function_view."""

import tkinter as tk
from tkinter import ttk
from typing import Dict, Optional

from core.config import Config
from models.dataclasses import FunctionInfo

from ui.widgets.line_numbers import LineNumbers
from ui.widgets.code_text import CodeText
from ui.widgets.syntax_hl import SyntaxHL

class FunctionView(tk.Frame):
    def __init__(self, parent, theme: Dict[str, str], name: str = ""):
        super().__init__(parent, bg=theme['bg'])
        self.theme = theme
        self.func_name = name
        self._build()
       
    def _build(self) -> None:
        hdr = tk.Frame(self, bg=self.theme['bg2'])
        hdr.pack(fill='x')
       
        self.title = tk.Label(hdr, text=f"🔧 {self.func_name}()",
                              bg=self.theme['bg2'], fg=self.theme['fg'],
                              font=('Segoe UI', 11, 'bold'))
        self.title.pack(side='left', padx=10, pady=5)
       
        self.info = tk.Label(hdr, text="", bg=self.theme['bg2'],
                            fg=self.theme['fg2'], font=('Segoe UI', 9))
        self.info.pack(side='right', padx=10, pady=5)
       
        container = tk.Frame(self, bg=self.theme['bg'])
        container.pack(fill='both', expand=True)
       
        self.line_nums = LineNumbers(container, None, self.theme)
        self.line_nums.pack(side='left', fill='y')
       
        self.text = CodeText(container, self.theme)
        scroll = ttk.Scrollbar(container, command=self.text.yview)
        self.text.configure(yscrollcommand=lambda *a: self.line_nums.redraw())
       
        scroll.pack(side='right', fill='y')
        self.text.pack(side='left', fill='both', expand=True)
       
        self.line_nums.text = self.text
        self.hl = SyntaxHL(self.text, self.theme)
       
        self.text.bind('<KeyRelease>', self._on_key)
       
    def _on_key(self, e=None) -> None:
        self.line_nums.redraw()
        previous_job = getattr(self, '_hl_job', None)
        if previous_job:
            try:
                self.after_cancel(previous_job)
            except (tk.TclError, ValueError):
                pass
        self._hl_job = self.after(Config.HIGHLIGHT_DELAY_MS, self.hl.highlight)
       
    def set_function(self, func: Optional[FunctionInfo]) -> None:
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
       
        if func:
            self.text.insert('1.0', func.body)
            lines = func.end_line - func.start_line + 1
            self.info.config(text=f"Linie {func.start_line}-{func.end_line} ({lines})")
            self.title.config(text=f"🔧 {func.name}()")
        else:
            self.text.insert('1.0', f"// Funkcja {self.func_name}() nie znaleziona\n\n"
                                    f"void {self.func_name}() {{\n  \n}}")
            self.info.config(text="Brak")
           
        self.line_nums.redraw()
        self.hl.highlight()
       
    def get_content(self) -> str:
        return self.text.get('1.0', 'end-1c')
       
    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        self.configure(bg=theme['bg'])
        self.text.update_theme(theme)
        self.line_nums.update_theme(theme)
        self.hl.update_theme(theme)
        self.hl.highlight()


# ============================================================================
# DIFF WORKER (bez zmian)
# ============================================================================