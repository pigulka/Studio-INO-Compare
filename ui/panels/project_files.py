#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.panels.project_files."""

from core.safe import swallow
import tkinter as tk
import os
from typing import Dict

from core.logger import logger
class ProjectFilesPanel(tk.Frame):
    """
    Lista plików projektu (FIX35): wiersze z plakietką typu pliku,
    podświetlenie po najechaniu, klik = otwórz (jak w nowoczesnych IDE).
    Obsługiwane rozszerzenia: ".ino", ".h", ".hpp", ".cpp", ".c", ".json", ".txt", ".md"
    """

    EXTS = (".ino", ".h", ".hpp", ".cpp", ".c", ".json", ".txt", ".md")
    BADGES = {".ino": ("INO", "accent"), ".h": ("H", "function"), ".hpp": ("HPP", "function"),
              ".cpp": ("CPP", "success"), ".c": ("C", "success"), ".json": ("JSON", "preproc"),
              ".txt": ("TXT", "fg3"), ".md": ("MD", "fg3")}

    def __init__(self, parent, theme: Dict[str, str]):
        super().__init__(parent, bg=theme['bg2'])
        self.theme = theme
        self.open_cb = None
        self.current_folder = None
        self.active_path = None
        self._rows = []
        self._build()

    def _build(self):
        from ui.theme import Fonts
        t = self.theme
        top = tk.Frame(self, bg=t['bg2'])
        top.pack(fill="x")
        self.folder_lbl = tk.Label(top, text="Brak folderu projektu", bg=t['bg2'], fg=t['fg2'],
                                   font=Fonts.ui(9), anchor="w")
        self.folder_lbl.pack(side="left", fill="x", expand=True, padx=(14, 4), pady=(0, 6))
        self.refresh_btn = tk.Label(top, text="⟳", bg=t['bg2'], fg=t['fg2'], cursor="hand2",
                                    font=Fonts.ui(11), padx=8)
        self.refresh_btn.pack(side="right", padx=6)
        self.refresh_btn.bind("<Button-1>", lambda e: self.refresh())
        self.top = top

        self.rows_frame = tk.Frame(self, bg=t['bg2'])
        self.rows_frame.pack(fill="both", expand=True, padx=6)

        # zgodność wstecz: niewidoczna lista z nazwami plików
        self.listbox = tk.Listbox(self)

    def set_open_callback(self, cb):
        self.open_cb = cb

    def set_folder(self, folder: str):
        self.current_folder = folder
        self.refresh()

    def set_active(self, path) -> None:
        self.active_path = os.path.normpath(path) if path else None
        self._style_rows()

    def _files(self):
        files = []
        for name in os.listdir(self.current_folder):
            path = os.path.join(self.current_folder, name)
            if os.path.isfile(path) and name.lower().endswith(self.EXTS):
                files.append(name)

        def key(n):
            ln = n.lower()
            if ln.endswith(".ino"):
                return (0, ln)
            if ln.endswith((".h", ".hpp")):
                return (1, ln)
            if ln.endswith((".cpp", ".c")):
                return (2, ln)
            return (3, ln)

        return sorted(files, key=key)

    def refresh(self):
        from ui.theme import Fonts
        t = self.theme
        for w in self.rows_frame.winfo_children():
            w.destroy()
        self._rows = []
        self.listbox.delete(0, "end")
        if not self.current_folder or not os.path.isdir(self.current_folder):
            self.folder_lbl.config(text="Brak folderu projektu")
            tk.Label(self.rows_frame, text="Otwórz szkic .ino, aby zobaczyć pliki projektu.",
                     bg=t['bg2'], fg=t['fg3'], font=Fonts.ui(9), wraplength=200,
                     justify="left").pack(anchor="w", padx=8, pady=6)
            return
        self.folder_lbl.config(text=os.path.basename(os.path.normpath(self.current_folder)))
        try:
            files = self._files()
        except Exception as e:
            logger.error(f"Błąd odczytu folderu {self.current_folder}: {e}")
            tk.Label(self.rows_frame, text="Błąd odczytu folderu", bg=t['bg2'], fg=t['error_fg'],
                     font=Fonts.ui(9)).pack(anchor="w", padx=8, pady=6)
            return

        for name in files:
            self.listbox.insert("end", name)
            ext = os.path.splitext(name)[1].lower()
            badge, color_key = self.BADGES.get(ext, (ext[1:4].upper(), "fg3"))
            row = tk.Frame(self.rows_frame, bg=t['bg2'], cursor="hand2")
            row.pack(fill="x", pady=1)
            b = tk.Label(row, text=badge, width=4, anchor="w", bg=t['bg2'], fg=t.get(color_key, t['fg2']),
                         font=Fonts.mono(8, "bold"))
            b.pack(side="left", padx=(8, 4), pady=5)
            n = tk.Label(row, text=name, anchor="w", bg=t['bg2'], fg=t['fg'], font=Fonts.ui(10))
            n.pack(side="left", fill="x", expand=True)
            full = os.path.normpath(os.path.join(self.current_folder, name))
            item = {"row": row, "badge": b, "name": n, "path": full, "hover": False}
            self._rows.append(item)
            for w in (row, b, n):
                w.bind("<Enter>", lambda e, it=item: self._hover(it, True))
                w.bind("<Leave>", lambda e, it=item: self._hover(it, False))
                w.bind("<Button-1>", lambda e, p=full: self._open(p))
        self._style_rows()

    def _hover(self, item, on):
        item["hover"] = on
        self._style_rows()

    def _style_rows(self):
        t = self.theme
        for it in self._rows:
            active = self.active_path and it["path"] == self.active_path
            bg = t['select_bg'] if active else (t['surface_hi'] if it["hover"] else t['bg2'])
            for w in (it["row"], it["badge"], it["name"]):
                try:
                    w.config(bg=bg)
                except Exception:
                    swallow('project_files')

    def _open(self, full):
        if self.open_cb:
            self.set_active(full)
            self.open_cb(full)

    def _on_open(self, e=None):
        """Zgodność: otwiera plik zaznaczony w (ukrytej) liście."""
        sel = self.listbox.curselection()
        if not sel or not self.open_cb:
            return
        self._open(os.path.join(self.current_folder, self.listbox.get(sel[0])))

    def update_theme(self, theme):
        self.theme = theme
        t = theme
        for w in (self, self.top, self.rows_frame):
            w.configure(bg=t['bg2'])
        self.folder_lbl.configure(bg=t['bg2'], fg=t['fg2'])
        self.refresh_btn.configure(bg=t['bg2'], fg=t['fg2'])
        self.refresh()


# ============================================================
# ====================== LOCAL AI PANEL ======================
# ============================================================
