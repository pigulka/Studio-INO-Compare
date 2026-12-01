#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.widgets.code_text."""

from core.safe import swallow
import tkinter as tk
from typing import Dict

from core.config import Config

class CodeText(tk.Text):
    """Pole kodu (FIX35: czcionka mono z systemu, odstęp linii, podświetlenie bieżącej linii)."""

    def __init__(self, parent, theme: Dict[str, str], **kw):
        from ui.theme import Fonts
        super().__init__(parent, bg=theme.get('editor_bg', theme['bg']), fg=theme['fg'],
                        insertbackground=theme.get('accent', theme['fg']),
                        insertwidth=2,
                        selectbackground=theme['select_bg'],
                        selectforeground=theme['select_fg'],
                        inactiveselectbackground=theme['select_bg'],
                        font=Fonts.mono(11), undo=True,
                        maxundo=Config.MAX_UNDO_STEPS,
                        spacing1=2, spacing3=2, padx=10, pady=8,
                        wrap='none', relief='flat', borderwidth=0,
                        highlightthickness=0, **kw)
        self.theme = theme
        self.tag_configure("current_line", background=theme.get('current_line', theme['bg']))
        self.tag_lower("current_line")
        for seq in ("<KeyRelease>", "<ButtonRelease-1>", "<<Modified>>"):
            self.bind(seq, self._mark_current_line, add="+")

    def _mark_current_line(self, _e=None) -> None:
        try:
            self.tag_remove("current_line", "1.0", "end")
            self.tag_add("current_line", "insert linestart", "insert lineend+1c")
        except Exception:
            swallow('code_text')

    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        self.configure(bg=theme.get('editor_bg', theme['bg']), fg=theme['fg'],
                      insertbackground=theme.get('accent', theme['fg']),
                      selectbackground=theme['select_bg'],
                      selectforeground=theme['select_fg'],
                      inactiveselectbackground=theme['select_bg'])
        self.tag_configure("current_line", background=theme.get('current_line', theme['bg']))


# ============================================================================
# SYSTEM ZAKŁADEK
# ============================================================================
