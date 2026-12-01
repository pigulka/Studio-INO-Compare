#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.widgets.line_numbers."""

import tkinter as tk
from tkinter import font
from typing import Dict

class LineNumbers(tk.Canvas):
    """Numery linii (FIX35: tło edytora, aktywna linia wyróżniona)."""

    def __init__(self, parent, text, theme):
        from ui.theme import Fonts
        super().__init__(parent, width=52, bg=theme.get('editor_bg', theme['bg']), highlightthickness=0, bd=0)
        self.text = text
        self.theme = theme
        self.font = font.Font(family=Fonts.mono_family(), size=11)

    def redraw(self) -> None:
        self.delete('all')
        if not self.text:
            return
        try:
            cur = self.text.index('insert').split('.')[0]
        except Exception:
            cur = ""
        try:
            width = max(52, self.font.measure("0" * (len(self.text.index('end-1c').split('.')[0]) + 1)) + 22)
            if int(self.cget('width')) != width:
                self.configure(width=width)
        except Exception:
            width = 52
        i = self.text.index('@0,0')
        while True:
            dline = self.text.dlineinfo(i)
            if not dline:
                break
            num = i.split('.')[0]
            color = self.theme['fg'] if num == cur else self.theme.get('line_fg', self.theme['fg2'])
            # dline[1] = góra linii, dline[3] = wysokość; wyrównujemy do linii bazowej tekstu
            self.create_text(width - 12, dline[1] + dline[4], anchor='se', text=num,
                             font=self.font, fill=color)
            i = self.text.index(f'{i}+1line')

    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        self.configure(bg=theme.get('editor_bg', theme['bg']))
        self.redraw()
