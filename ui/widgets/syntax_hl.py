#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.widgets.syntax_hl."""

from core.safe import swallow
import tkinter as tk
import re
from typing import Dict, Tuple, Optional

from core.logger import logger
from core.constants import KEYWORDS

class SyntaxHL:
    def __init__(self, text: tk.Text, theme: Dict[str, str]):
        self.text = text
        self.theme = theme
        self._cache: Dict[Tuple[str, str], int] = {}
        self._cache_max = 200
        self._last_content_hash: Optional[int] = None
        self._setup()
       
    def _setup(self) -> None:
        # Konfigurujemy tagi składni jawnie i ustawiamy ich priorytet.
        # Dzięki temu inne tagi edytora (np. zaznaczenie linii) nie mogą
        # przypadkowo przykryć koloru tekstu po przełączeniu zakładki.
        tag_colors = [
            ('kw', self.theme['keyword']),
            ('fn', self.theme['function']),
            ('ty', self.theme['type']),
            ('cn', self.theme['constant']),
            ('st', self.theme['string']),
            ('cm', self.theme['comment']),
            ('nm', self.theme['number']),
            ('pp', self.theme['preproc']),
        ]
        for tag, color in tag_colors:
            self.text.tag_configure(tag, foreground=color)
            try:
                self.text.tag_raise(tag)
            except Exception:
                swallow('syntax_hl')

    def invalidate(self) -> None:
        """Unieważnia cache kolorowania po zmianie treści/karty/motywu."""
        self._last_content_hash = None
        self._cache.clear()

    def highlight(self, force: bool = False) -> None:
        content = self.text.get('1.0', 'end-1c')
        content_hash = hash(content)

        if not force and content_hash == self._last_content_hash:
            return
        self._last_content_hash = content_hash
       
        for tag in ['kw','fn','ty','cn','st','cm','nm','pp']:
            self.text.tag_remove(tag, '1.0', 'end')
           
        patterns = [
            (r'#\w+.*$', 'pp', re.MULTILINE),
            (r'//.*$', 'cm', re.MULTILINE),
            (r'/\*.*?\*/', 'cm', re.DOTALL),
            (r'"[^"\\]*(?:\\.[^"\\]*)*"', 'st', 0),
            (r"'[^']*'", 'st', 0),
            (r'\b\d+\.?\d*\b', 'nm', 0),
        ]
       
        for p, t, f in patterns:
            for m in re.finditer(p, content, f):
                self.text.tag_add(t, f'1.0+{m.start()}c', f'1.0+{m.end()}c')
               
        for cat, kws in KEYWORDS.items():
            tag = {'control':'kw', 'types':'ty', 'funcs':'fn', 'consts':'cn'}[cat]
            for kw in kws:
                for m in re.finditer(rf'\b{kw}\b', content):
                    self.text.tag_add(tag, f'1.0+{m.start()}c', f'1.0+{m.end()}c')
                   
    def _cache_trim(self) -> None:
        try:
            if len(self._cache) <= self._cache_max:
                return

            remove_n = max(20, int(self._cache_max * 0.25))
            keys = list(self._cache.keys())[:remove_n]
            for k in keys:
                self._cache.pop(k, None)
        except Exception:
            swallow('syntax_hl')

                   
    def highlight_visible(self, force: bool = False) -> None:
        try:
            first_visible = self.text.index("@0,0")
            last_visible = self.text.index(f"@0,{self.text.winfo_height()}")
           
            first_line = max(1, int(first_visible.split('.')[0]) - 5)
            last_line = int(last_visible.split('.')[0]) + 5
           
            start = f"{first_line}.0"
            end = f"{last_line}.end"
           
            content = self.text.get(start, end)
            content_hash = hash(content)
           
            cache_key = (start, end)
            if not force and self._cache.get(cache_key) == content_hash:
                return
            self._cache[cache_key] = content_hash
           
            self._cache_trim()
               
            self._highlight_range(start, end, content)
        except Exception as e:
            logger.error(f"Błąd podświetlania widocznego obszaru: {e}")
            self.highlight()
           
    def _highlight_range(self, start: str, end: str, content: str) -> None:
        for tag in ['kw','fn','ty','cn','st','cm','nm','pp']:
            self.text.tag_remove(tag, start, end)
       
        patterns = [
            (r'#\w+.*$', 'pp', re.MULTILINE),
            (r'//.*$', 'cm', re.MULTILINE),
            (r'/\*.*?\*/', 'cm', re.DOTALL),
            (r'"[^"\\]*(?:\\.[^"\\]*)*"', 'st', 0),
            (r"'[^']*'", 'st', 0),
            (r'\b\d+\.?\d*\b', 'nm', 0),
        ]
       
        for p, t, f in patterns:
            for m in re.finditer(p, content, f):
                start_pos = f"{start}+{m.start()}c"
                end_pos = f"{start}+{m.end()}c"
                self.text.tag_add(t, start_pos, end_pos)
               
        for cat, kws in KEYWORDS.items():
            tag = {'control':'kw', 'types':'ty', 'funcs':'fn', 'consts':'cn'}[cat]
            for kw in kws:
                for m in re.finditer(rf'\b{kw}\b', content):
                    start_pos = f"{start}+{m.start()}c"
                    end_pos = f"{start}+{m.end()}c"
                    self.text.tag_add(tag, start_pos, end_pos)
                   
    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        self._setup()