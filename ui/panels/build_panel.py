#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.panels.build_panel."""

from core.safe import swallow
import tkinter as tk
from tkinter import ttk, messagebox
import re
import os
from typing import Dict, List, Tuple

from core.config import Config
from core.utils import _safe_open_path
from models.dataclasses import CompileIssue



class BuildPanel(tk.Frame):
    def __init__(self, parent, theme: Dict[str, str]):
        super().__init__(parent, bg=theme['bg'])
        self.theme = theme
        self.issues: List[CompileIssue] = []
        self.goto_cb = None
        self._link_targets: Dict[str, Tuple[str, int]] = {}
        self.on_save_log = None
        self.root = None
        self.ai_assistant = None  # Referencja do panelu AI
        self.on_build_failed_cb = None  # Callback dla nieudanej kompilacji
        self._build()

    def _build(self):
        """FIX35: pasek akcji + log kompilacji obok listy problemów."""
        from ui.theme import Fonts
        t = self.theme
        top = tk.Frame(self, bg=t['bg'])
        top.pack(fill='x', padx=10, pady=(6, 4))
        self._top = top

        self.status = tk.StringVar(value="Gotowy")
        self.status_lbl = tk.Label(top, textvariable=self.status, bg=t['bg'], fg=t['fg'],
                                   font=Fonts.ui(9, "bold"))
        self.status_lbl.pack(side='left')

        self.pbar = ttk.Progressbar(top, mode='indeterminate', length=140)
        self.pbar.stop()  # FIX35: widoczny tylko w trakcie pracy (start_busy)

        def action(text, cmd):
            b = tk.Label(top, text=text, bg=t['bg'], fg=t['fg2'], font=Fonts.ui(9),
                         padx=8, pady=2, cursor="hand2")
            b.pack(side='right', padx=1)
            b.bind("<Button-1>", lambda e: cmd())
            b.bind("<Enter>", lambda e: b.config(fg=self.theme['fg'], bg=self.theme['surface_hi']))
            b.bind("<Leave>", lambda e: b.config(fg=self.theme['fg2'], bg=self.theme['bg']))
            self._actions.append(b)
            return b

        self._actions = []
        action("Dobierz FQBN", self._scan_and_fix)
        action("Test sieci", self._open_network_test)
        action("Plik logu", lambda: _safe_open_path(Config.LOG_FILE))
        action("Folder logów", lambda: _safe_open_path(Config.LOG_DIR))

        split = tk.PanedWindow(self, orient='horizontal', bg=t['border'], bd=0, sashwidth=1,
                               showhandle=False, opaqueresize=True)
        split.pack(fill='both', expand=True)
        self._split = split

        # log kompilacji (lewa, większa część)
        con = tk.Frame(split, bg=t['editor_bg'])
        self.console = tk.Text(con, height=10, bg=t['editor_bg'], fg=t['fg'], insertbackground=t['fg'],
                               font=Fonts.mono(9), relief='flat', bd=0, padx=12, pady=6, wrap='none',
                               highlightthickness=0, spacing1=1, spacing3=1)
        cscr = ttk.Scrollbar(con, command=self.console.yview, style="Thin.Vertical.TScrollbar")
        self.console.configure(yscrollcommand=cscr.set)
        cscr.pack(side='right', fill='y')
        self.console.pack(fill='both', expand=True)
        split.add(con, minsize=200, stretch="always")
        self._console_frame = con

        # problemy (prawa)
        mid = tk.Frame(split, bg=t['bg2'])
        self.problems_lbl = tk.Label(mid, text="PROBLEMY", bg=t['bg2'], fg=t['fg3'],
                                     font=Fonts.ui(8, "bold"), anchor='w', padx=10, pady=4)
        self.problems_lbl.pack(fill='x')
        self.tree = ttk.Treeview(mid, columns=("typ", "plik", "linia", "opis"), show="headings", height=6)
        self.tree.heading("typ", text="Typ")
        self.tree.heading("plik", text="Plik")
        self.tree.heading("linia", text="Linia")
        self.tree.heading("opis", text="Opis")
        self.tree.column("typ", width=80, anchor="w", stretch=False)
        self.tree.column("plik", width=120, anchor="w", stretch=False)
        self.tree.column("linia", width=50, anchor="center", stretch=False)
        self.tree.column("opis", width=360, anchor="w")
        scr = ttk.Scrollbar(mid, command=self.tree.yview, style="Thin.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=scr.set)
        scr.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", self._on_issue_double)
        split.add(mid, minsize=220, width=360, stretch="never")
        self._mid = mid

        self.console.config(state='disabled')

    def set_goto_callback(self, cb):
        self.goto_cb = cb

    def set_save_log_callback(self, cb):
        self.on_save_log = cb

    def set_ai_assistant(self, ai_panel):
        """Ustawia referencję do panelu asystenta AI"""
        self.ai_assistant = ai_panel

    def set_on_build_failed(self, callback):
        """Ustawia callback wywoływany po nieudanej kompilacji"""
        self.on_build_failed_cb = callback

    def _scan_and_fix(self):
        if self.root and hasattr(self.root, 'scan_and_fix_fqbn'):
            self.root.scan_and_fix_fqbn()
        else:
            root = self.winfo_toplevel()
            if hasattr(root, 'scan_and_fix_fqbn'):
                root.scan_and_fix_fqbn()
            else:
                messagebox.showwarning("Błąd", "Nie można wywołać skanowania FQBN")

    def start_busy(self, text: str = "Praca..."):
        self.status.set(text)
        try:
            if not self.pbar.winfo_ismapped():
                self.pbar.pack(side='left', padx=12, after=self.status_lbl)
            self.pbar.start(12)
        except Exception:
            swallow('build_panel')

    def stop_busy(self, text: str = "Gotowy"):
        self.status.set(text)
        try:
            self.pbar.stop()
            self.pbar.pack_forget()
        except Exception:
            swallow('build_panel')

    def _on_issue_double(self, e=None):
        sel = self.tree.selection()
        if not sel:
            return
        try:
            idx = int(sel[0])
        except Exception:
            return
        if idx < 0 or idx >= len(self.issues):
            return
        it = self.issues[idx]
        if self.goto_cb:
            try:
                self.goto_cb(it.file, it.line)
            except TypeError:
                self.goto_cb(it.line)

    def _on_save_log(self):
        try:
            if callable(self.on_save_log):
                self.on_save_log()
        except Exception:
            swallow('build_panel')

    def _open_network_test(self):
        try:
            if hasattr(self, "root") and self.root:
                if hasattr(self.root, "_open_network_test_window"):
                    self.root._open_network_test_window()
                    return
            r = tk._default_root
            if r and hasattr(r, "_open_network_test_window"):
                r._open_network_test_window()
        except Exception:
            swallow('build_panel')

    def set_output(self, text: str):
        self.console.config(state="normal")
        self.console.delete("1.0", "end")
        self.console.insert("end", text)

        for tag in list(self._link_targets.keys()):
            try:
                self.console.tag_delete(tag)
            except Exception:
                swallow('build_panel')
        self._link_targets.clear()

        try:
            self.console.tag_configure("filelink", foreground=self.theme.get("accent", "#007acc"), underline=1)
        except Exception:
            swallow('build_panel')

        rx = re.compile(r'(?P<path>(?:[A-Za-z]:\\|/|\\\\)[^\s:<>\"]+\.(?:ino|pde|c|cc|cpp|cxx|h|hpp|hh|S|s)):(?P<line>\d+)(?::(?P<col>\d+))?')

        norm = text.replace("\r\n", "\n").replace("\r", "\n")
        for m in rx.finditer(norm):
            p = m.group("path")
            ln = int(m.group("line"))

            start_pos = m.start()
            end_pos = m.end()

            line_no = norm.count("\n", 0, start_pos) + 1
            last_nl = norm.rfind("\n", 0, start_pos)
            col_no = start_pos - (last_nl + 1 if last_nl >= 0 else 0)

            end_line_no = norm.count("\n", 0, end_pos) + 1
            if end_line_no != line_no:
                continue
            end_col_no = col_no + (end_pos - start_pos)

            start_idx = f"{line_no}.{col_no}"
            end_idx = f"{line_no}.{end_col_no}"

            tag = f"filelink_{line_no}_{col_no}_{len(self._link_targets)}"
            self._link_targets[tag] = (p, ln)

            try:
                self.console.tag_add(tag, start_idx, end_idx)
                self.console.tag_add("filelink", start_idx, end_idx)

                def _make_cb(t=tag):
                    def _cb(ev=None):
                        if t not in self._link_targets:
                            return
                        fp, lno = self._link_targets[t]
                        if self.goto_cb:
                            try:
                                self.goto_cb(fp, lno)
                            except TypeError:
                                self.goto_cb(lno)
                    return _cb

                self.console.tag_bind(tag, "<Button-1>", _make_cb())
                self.console.tag_bind(tag, "<Enter>", lambda e: self.console.config(cursor="hand2"))
                self.console.tag_bind(tag, "<Leave>", lambda e: self.console.config(cursor=""))
            except Exception:
                swallow('build_panel')

        self.console.config(state="disabled")
        self.console.see("end")

        # Sprawdź czy to błąd kompilacji i wywołaj callback
        if "error:" in text.lower() and self.on_build_failed_cb:
            self.on_build_failed_cb(text)

    def set_issues(self, issues: List[CompileIssue]):
        self.issues = issues
        for item in self.tree.get_children():
            self.tree.delete(item)

        for i, it in enumerate(issues):
            self.tree.insert("", "end", iid=str(i), values=(
                it.severity,
                os.path.basename(it.file),
                it.line,
                it.message
            ))

    def append_output(self, text: str):
        # najpierw to, co czeka w kolejce – zachowanie kolejności linii
        if getattr(self, "_out_queue", None) is not None and not self._out_queue.empty():
            self._flush_output()
        try:
            self.console.config(state="normal")
            self.console.insert("end", text + "\n")
            self.console.see("end")
            self.console.config(state="disabled")
        except Exception:
            swallow('build_panel')

    def update_theme(self, theme):
        self.theme = theme
        t = theme
        try:
            self.configure(bg=t['bg'])
            self._top.configure(bg=t['bg'])
            self.status_lbl.configure(bg=t['bg'], fg=t['fg'])
            for b in self._actions:
                b.configure(bg=t['bg'], fg=t['fg2'])
            self._split.configure(bg=t['border'])
            self._console_frame.configure(bg=t['editor_bg'])
            self.console.configure(bg=t['editor_bg'], fg=t['fg'], insertbackground=t['fg'])
            self._mid.configure(bg=t['bg2'])
            self.problems_lbl.configure(bg=t['bg2'], fg=t['fg3'])
        except Exception:
            swallow('build_panel')

    def post_output(self, text: str) -> None:
        """Bezpieczne z dowolnego wątku: dopisuje linię do logu kompilacji."""
        q = getattr(self, "_out_queue", None)
        if q is None:
            import queue as _queue
            q = self._out_queue = _queue.Queue()
        q.put(str(text))
        if not getattr(self, "_out_scheduled", False):
            self._out_scheduled = True
            try:
                self.after(0, self._flush_output)
            except Exception:
                self._out_scheduled = False

    def _flush_output(self) -> None:
        import queue as _queue
        q = getattr(self, "_out_queue", None)
        self._out_scheduled = False
        if q is None:
            return
        lines = []
        try:
            while True:
                lines.append(q.get_nowait())
        except _queue.Empty:
            pass
        if not lines:
            return
        try:
            self.console.config(state="normal")
            self.console.insert("end", "\n".join(lines) + "\n")
            over = int(self.console.index("end-1c").split(".")[0]) - self.MAX_CONSOLE_LINES
            if over > 0:
                self.console.delete("1.0", f"{over + 1}.0")
            self.console.see("end")
            self.console.config(state="disabled")
        except Exception:
            swallow('build_panel')
