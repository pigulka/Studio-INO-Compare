#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.editors.code_editor."""

from core.safe import swallow
import tkinter as tk
from tkinter import ttk
from typing import Dict

from ui.widgets.line_numbers import LineNumbers
from ui.widgets.code_text import CodeText
from ui.widgets.syntax_hl import SyntaxHL
from core.config import Config

class CodeEditor(tk.Frame):
    def __init__(self, parent, theme: Dict[str, str]):
        super().__init__(parent, bg=theme['bg'])

        self.theme = theme
        self.font_size = 11
        self.modified = False
        self.autosave = None

        self.on_modified_cb = None

        self._hl_after_id = None
        self._hl_job = None

        self._build()

    def _build(self) -> None:
        container = tk.Frame(self, bg=self.theme.get('editor_bg', self.theme['bg']))
        container.pack(fill='both', expand=True)
        self._container = container

        self.line_nums = LineNumbers(container, None, self.theme)
        self.line_nums.pack(side='left', fill='y')

        self.text = CodeText(container, self.theme)

        yscroll = ttk.Scrollbar(container, command=self.text.yview, style="Thin.Vertical.TScrollbar")
        xscroll = ttk.Scrollbar(self, orient='horizontal', command=self.text.xview,
                                style="Thin.Horizontal.TScrollbar")
        self._yscroll = yscroll

        self.text.configure(
            yscrollcommand=self._on_scroll,
            xscrollcommand=xscroll.set
        )

        yscroll.pack(side='right', fill='y')
        self.text.pack(side='left', fill='both', expand=True)
        xscroll.pack(side='bottom', fill='x')

        self.line_nums.text = self.text

        self.hl = SyntaxHL(self.text, self.theme)

        self.text.bind('<KeyRelease>', self._on_key)
        self.text.bind('<MouseWheel>', lambda e: self.line_nums.redraw())
        self.text.bind('<ButtonRelease-1>', lambda e: (self.text._mark_current_line(), self.line_nums.redraw()), add='+')
        self.text.bind('<<Modified>>', self._on_mod)

        try:
            self.text.edit_modified(False)
        except Exception:
            swallow('code_editor')

    def _on_scroll(self, *args) -> None:
        # FIX35: wcześniej pasek przewijania nie dostawał pozycji (stał w miejscu)
        try:
            self._yscroll.set(*args)
        except Exception:
            swallow('code_editor')
        try:
            self.line_nums.redraw()
        except Exception:
            swallow('code_editor')

    def _on_key(self, e=None) -> None:
        try:
            self.text._mark_current_line()
        except Exception:
            swallow('code_editor')
        try:
            self.line_nums.redraw()
        except Exception:
            swallow('code_editor')

        try:
            if self._hl_job:
                self.after_cancel(self._hl_job)
        except Exception:
            swallow('code_editor')

        try:
            self._hl_job = self.after(
                Config.HIGHLIGHT_DELAY_MS,
                lambda: self.hl.highlight_visible(force=False)
            )
        except Exception:
            swallow('code_editor')

    def _on_mod(self, e=None) -> None:
        try:
            if not self.text.edit_modified():
                return

            self.modified = True

            if callable(self.on_modified_cb):
                self.on_modified_cb()

            # <<Modified>> obejmuje także wklejanie/programowe zmiany tekstu,
            # nie tylko zwykły KeyRelease. Kolorowanie jest więc odporne
            # na sposób wprowadzenia kodu.
            try:
                if self._hl_job:
                    self.after_cancel(self._hl_job)
                self._hl_job = self.after(
                    Config.HIGHLIGHT_DELAY_MS,
                    lambda: self.hl.highlight_visible(force=False)
                )
            except Exception:
                swallow('code_editor')

            self.text.edit_modified(False)

        except Exception:
            swallow('code_editor')

    def get_content(self) -> str:
        try:
            return self.text.get('1.0', 'end-1c')
        except Exception:
            return ""

    def set_content(self, content: str) -> None:
        try:
            self.text.delete('1.0', 'end')
            self.text.insert('1.0', content)
        except Exception:
            swallow('code_editor')

        self.modified = False

        try:
            self.text.edit_modified(False)
            # FIX31: Ctrl+Z nie może cofnąć do treści poprzedniej zakładki
            self.text.edit_reset()
        except Exception:
            swallow('code_editor')

        try:
            self.line_nums.redraw()
        except Exception:
            swallow('code_editor')

        try:
            self.hl.invalidate()
            self.hl.highlight(force=True)
        except Exception:
            swallow('code_editor')

    def goto_line(self, ln: int) -> None:
        try:
            ln = int(ln)
        except Exception:
            return

        if ln < 1:
            ln = 1

        idx = f"{ln}.0"
        try:
            self.text.mark_set('insert', idx)
            self.text.see(idx)
        except Exception:
            return

        tag = 'hl_line'
        try:
            self.text.tag_configure(tag, background=self.theme.get('select_bg', '#3a3a3a'))
            self.text.tag_remove(tag, '1.0', 'end')
            self.text.tag_add(tag, f"{ln}.0", f"{ln}.0 lineend+1c")
        except Exception:
            swallow('code_editor')

        try:
            if self._hl_after_id:
                self.after_cancel(self._hl_after_id)
        except Exception:
            swallow('code_editor')

        try:
            self._hl_after_id = self.after(1500, lambda: self.text.tag_remove(tag, '1.0', 'end'))
        except Exception:
            swallow('code_editor')

    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        try:
            self.configure(bg=theme['bg'])
            self._container.configure(bg=theme.get('editor_bg', theme['bg']))
        except Exception:
            swallow('code_editor')

        try:
            self.text.update_theme(theme)
        except Exception:
            swallow('code_editor')

        try:
            self.line_nums.update_theme(theme)
        except Exception:
            swallow('code_editor')

        try:
            self.hl.update_theme(theme)
            self.hl.highlight(force=True)
        except Exception:
            swallow('code_editor')

    def set_font_size(self, size: int) -> None:
        try:
            self.font_size = int(size)
        except Exception:
            return

        try:
            from ui.theme import Fonts
            self.text.configure(font=Fonts.mono(self.font_size))
        except Exception:
            swallow('code_editor')

        try:
            self.line_nums.font.configure(size=self.font_size)
            self.line_nums.redraw()
        except Exception:
            swallow('code_editor')


# ============================================================================
# WIDOK FUNKCJI (bez zmian)
# ============================================================================
