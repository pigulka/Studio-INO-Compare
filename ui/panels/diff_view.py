#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.panels.diff_view."""

import tkinter as tk
from tkinter import ttk, messagebox
import difflib
import os
import threading
import queue
from typing import Dict, List, Optional, Any

from ui.widgets.line_numbers import LineNumbers
from ui.widgets.code_text import CodeText

from analyzers.code_analyzer import CodeAnalyzer
from core.logger import logger

class DiffView(tk.Frame):
    def __init__(self, parent, theme: Dict[str, str]):
        super().__init__(parent, bg=theme['bg'])
        self.theme = theme
        self.analyzer1 = CodeAnalyzer()
        self.analyzer2 = CodeAnalyzer()
        self.content1: Optional[str] = None
        self.content2: Optional[str] = None
        self.worker = DiffWorker()
        self.edit_mode = tk.BooleanVar(value=False)
        self._file1 = "Plik 1"
        self._file2 = "Plik 2"
        self._build()
       
    def _build(self) -> None:
        main_paned = ttk.PanedWindow(self, orient='horizontal')
        main_paned.pack(fill='both', expand=True)
       
        left = tk.Frame(main_paned, bg=self.theme['bg2'], width=260)
        left.pack_propagate(False)
        self._build_left(left)
        main_paned.add(left, weight=0)
       
        right = tk.Frame(main_paned, bg=self.theme['bg'])
        self._build_right(right)
        main_paned.add(right, weight=1)
       
    def _build_left(self, parent: tk.Frame) -> None:
        mode_frame = tk.LabelFrame(parent, text="Tryb porównania",
                                   bg=self.theme['bg2'], fg=self.theme['fg'])
        mode_frame.pack(fill='x', padx=5, pady=5)
       
        self.mode = tk.StringVar(value='files')
        modes = [("Całe pliki", 'files'), ("Wybrane funkcje", 'funcs'),
                 ("setup() 1↔2", 'setup'), ("loop() 1↔2", 'loop')]
        for txt, val in modes:
            tk.Radiobutton(mode_frame, text=txt, variable=self.mode, value=val,
                          bg=self.theme['bg2'], fg=self.theme['fg'],
                          selectcolor=self.theme['bg2'],
                          activebackground=self.theme['bg2'],
                          command=self._on_mode).pack(anchor='w', padx=5)
       
        self.edit_frame = tk.Frame(parent, bg=self.theme['bg2'])
        self.edit_frame.pack(fill='x', padx=5, pady=5)
       
        self.edit_cb = tk.Checkbutton(self.edit_frame, text="✏️ Tryb edycji",
                                      variable=self.edit_mode,
                                      bg=self.theme['bg2'], fg=self.theme['fg'],
                                      selectcolor=self.theme['bg2'],
                                      command=self._toggle_edit)
        self.edit_cb.pack(anchor='w')
       
        self.edit_warn = tk.Label(self.edit_frame,
                                  text="⚠️ Zmiany NIE są zapisywane!",
                                  bg=self.theme['error_bg'],
                                  fg=self.theme['error_fg'],
                                  font=('Segoe UI', 8))
       
        legend = tk.LabelFrame(parent, text="🎨 Legenda",
                               bg=self.theme['bg2'], fg=self.theme['fg'])
        legend.pack(fill='x', padx=5, pady=5)
       
        for key, txt in [('diff_add_bg', '➕ Dodane'),
                         ('diff_del_bg', '➖ Usunięte'),
                         ('diff_mod_bg', '📝 Zmienione')]:
            f = tk.Frame(legend, bg=self.theme['bg2'])
            f.pack(fill='x', padx=5, pady=1)
            tk.Label(f, text="  ", bg=self.theme[key], width=2).pack(side='left')
            tk.Label(f, text=txt, bg=self.theme['bg2'],
                    fg=self.theme['fg'], font=('Segoe UI', 8)).pack(side='left', padx=3)
       
        lists = tk.LabelFrame(parent, text="📋 Funkcje",
                              bg=self.theme['bg2'], fg=self.theme['fg'])
        lists.pack(fill='both', expand=True, padx=5, pady=5)
       
        tk.Label(lists, text="Plik 1:", bg=self.theme['bg2'],
                fg=self.theme['fg'], font=('Segoe UI', 9)).pack(fill='x', padx=5)
       
        f1 = tk.Frame(lists, bg=self.theme['bg2'])
        f1.pack(fill='x', padx=5, pady=2)
        scr1 = ttk.Scrollbar(f1)
        self.list1 = tk.Listbox(f1, bg=self.theme['bg'], fg=self.theme['fg'],
                                selectbackground=self.theme['select_bg'],
                                font=('Consolas', 9), height=6,
                                yscrollcommand=scr1.set, exportselection=False)
        scr1.config(command=self.list1.yview)
        self.list1.pack(side='left', fill='x', expand=True)
        scr1.pack(side='right', fill='y')
        self.list1.bind('<<ListboxSelect>>', lambda e: self._on_func_sel(1))
       
        tk.Label(lists, text="Plik 2:", bg=self.theme['bg2'],
                fg=self.theme['fg'], font=('Segoe UI', 9)).pack(fill='x', padx=5, pady=(10,0))
       
        f2 = tk.Frame(lists, bg=self.theme['bg2'])
        f2.pack(fill='x', padx=5, pady=2)
        scr2 = ttk.Scrollbar(f2)
        self.list2 = tk.Listbox(f2, bg=self.theme['bg'], fg=self.theme['fg'],
                                selectbackground=self.theme['select_bg'],
                                font=('Consolas', 9), height=6,
                                yscrollcommand=scr2.set, exportselection=False)
        scr2.config(command=self.list2.yview)
        self.list2.pack(side='left', fill='x', expand=True)
        scr2.pack(side='right', fill='y')
        self.list2.bind('<<ListboxSelect>>', lambda e: self._on_func_sel(2))
       
        tk.Button(lists, text="🔍 Porównaj funkcje",
                 bg=self.theme['button'], fg=self.theme['button_fg'],
                 relief='flat', command=self._cmp_funcs).pack(fill='x', padx=5, pady=5)
       
        tk.Button(lists, text="📄 Powrót do plików",
                 bg=self.theme['bg3'], fg=self.theme['fg'],
                 relief='flat', command=self._cmp_files).pack(fill='x', padx=5, pady=2)
       
        self.status = tk.Label(parent, text="", bg=self.theme['bg2'],
                               fg=self.theme['fg'], font=('Segoe UI', 9))
        self.status.pack(fill='x', padx=5, pady=5)
       
        self.stats = tk.Text(parent, bg=self.theme['bg2'], fg=self.theme['fg'],
                             height=4, font=('Consolas', 8), state='disabled')
        self.stats.pack(fill='x', padx=5, pady=5)
       
    def _build_right(self, parent: tk.Frame) -> None:
        hdr = tk.Frame(parent, bg=self.theme['bg2'])
        hdr.pack(fill='x')
       
        self.hdr1 = tk.Label(hdr, text="Plik 1", bg=self.theme['bg2'],
                             fg=self.theme['fg'], font=('Segoe UI', 10, 'bold'))
        self.hdr1.pack(side='left', expand=True, fill='x', padx=10, pady=5)
       
        self.hdr2 = tk.Label(hdr, text="Plik 2", bg=self.theme['bg2'],
                             fg=self.theme['fg'], font=('Segoe UI', 10, 'bold'))
        self.hdr2.pack(side='right', expand=True, fill='x', padx=10, pady=5)
       
        edit_frame = tk.Frame(parent, bg=self.theme['bg'])
        edit_frame.pack(fill='both', expand=True)
       
        lf = tk.Frame(edit_frame, bg=self.theme['bg'])
        lf.pack(side='left', fill='both', expand=True)
       
        self.lnums1 = LineNumbers(lf, None, self.theme)
        self.lnums1.pack(side='left', fill='y')
       
        self.text1 = CodeText(lf, self.theme, state='disabled', width=1)  # FIX35: równe kolumny
        self.text1.pack(side='left', fill='both', expand=True)
        self.lnums1.text = self.text1
       
        tk.Frame(edit_frame, width=2, bg=self.theme['border']).pack(side='left', fill='y')
       
        rf = tk.Frame(edit_frame, bg=self.theme['bg'])
        rf.pack(side='left', fill='both', expand=True)
       
        self.lnums2 = LineNumbers(rf, None, self.theme)
        self.lnums2.pack(side='left', fill='y')
       
        self.text2 = CodeText(rf, self.theme, state='disabled', width=1)  # FIX35: równe kolumny
        self.text2.pack(side='left', fill='both', expand=True)
        self.lnums2.text = self.text2
       
        scroll = ttk.Scrollbar(edit_frame, command=self._sync_scroll, style="Thin.Vertical.TScrollbar")
        scroll.pack(side='right', fill='y')
       
        self.text1.config(yscrollcommand=lambda *a: self._on_scroll(scroll, *a))
        self.text2.config(yscrollcommand=lambda *a: self._on_scroll(scroll, *a))
       
        for w in [self.text1, self.text2]:
            w.bind('<MouseWheel>', self._on_wheel)
           
        self._setup_tags()
       
    def _setup_tags(self) -> None:
        for t in [self.text1, self.text2]:
            t.tag_configure('add', background=self.theme.get('diff_add_bg', '#1e4620'))
            t.tag_configure('del', background=self.theme.get('diff_del_bg', '#5c2e2e'))
            t.tag_configure('mod', background=self.theme.get('diff_mod_bg', '#2a2a2a'))
            t.tag_configure('empty', background=self.theme['bg2'])
           
    def _sync_scroll(self, *args) -> None:
        self.text1.yview(*args)
        self.text2.yview(*args)
        self.lnums1.redraw()
        self.lnums2.redraw()
       
    def _on_scroll(self, scroll: ttk.Scrollbar, *args) -> None:
        scroll.set(*args)
        self.text1.yview('moveto', args[0])
        self.text2.yview('moveto', args[0])
        self.lnums1.redraw()
        self.lnums2.redraw()
       
    def _on_wheel(self, e) -> str:
        self._sync_scroll('scroll', -1 if e.delta > 0 else 1, 'units')
        return 'break'
       
    def _toggle_edit(self) -> None:
        if self.edit_mode.get():
            self.text1.config(state='normal')
            self.text2.config(state='normal')
            self.edit_warn.pack(pady=3)
            self.edit_frame.config(bg=self.theme['error_bg'])
            self.edit_cb.config(bg=self.theme['error_bg'])
        else:
            self.text1.config(state='disabled')
            self.text2.config(state='disabled')
            self.edit_warn.pack_forget()
            self.edit_frame.config(bg=self.theme['bg2'])
            self.edit_cb.config(bg=self.theme['bg2'])
           
    def _on_mode(self) -> None:
        mode = self.mode.get()
        if mode == 'files':
            self._cmp_files()
        elif mode == 'setup':
            self._cmp_setup()
        elif mode == 'loop':
            self._cmp_loop()
           
    def _on_func_sel(self, which: int) -> None:
        lst = self.list1 if which == 1 else self.list2
        ana = self.analyzer1 if which == 1 else self.analyzer2
        other_lst = self.list2 if which == 1 else self.list1
        other_ana = self.analyzer2 if which == 1 else self.analyzer1
       
        sel = lst.curselection()
        if not sel:
            return
        func = ana.functions[sel[0]]
       
        for i, f in enumerate(other_ana.functions):
            if f.name == func.name:
                other_lst.selection_clear(0, 'end')
                other_lst.selection_set(i)
                other_lst.see(i)
                break
               
    def compare(self, c1: str, c2: str, f1: str = "Plik 1", f2: str = "Plik 2") -> None:
        self.content1 = c1
        self.content2 = c2
        self._file1 = os.path.basename(f1) if os.path.isfile(f1) else f1
        self._file2 = os.path.basename(f2) if os.path.isfile(f2) else f2
       
        self.hdr1.config(text=self._file1)
        self.hdr2.config(text=self._file2)
       
        self.analyzer1.analyze(c1)
        self.analyzer2.analyze(c2)
       
        self.list1.delete(0, 'end')
        self.list2.delete(0, 'end')
        for f in self.analyzer1.functions:
            self.list1.insert('end', f"{f.name}()")
        for f in self.analyzer2.functions:
            self.list2.insert('end', f"{f.name}()")
           
        self._cmp_files()
       
    def _cmp_files(self) -> None:
        # Pusty plik jest poprawnym wejściem do porównania.
        # Rezygnujemy tylko wtedy, gdy oba źródła nie zostały jeszcze ustawione.
        if self.content1 is None and self.content2 is None:
            return
        self.mode.set('files')
        self.hdr1.config(text=self._file1)
        self.hdr2.config(text=self._file2)
        self.status.config(text="Porównywanie...")
        self.worker.start(self.content1.splitlines(), self.content2.splitlines())
        self._check_result()
       
    def _cmp_funcs(self) -> None:
        sel1 = self.list1.curselection()
        sel2 = self.list2.curselection()
       
        if not sel1 and not sel2:
            messagebox.showwarning("Uwaga", "Wybierz funkcję")
            return
           
        f1 = self.analyzer1.functions[sel1[0]] if sel1 else None
        f2 = self.analyzer2.functions[sel2[0]] if sel2 else None
       
        if f1 and not f2:
            for f in self.analyzer2.functions:
                if f.name == f1.name:
                    f2 = f
                    break
        elif f2 and not f1:
            for f in self.analyzer1.functions:
                if f.name == f2.name:
                    f1 = f
                    break
                   
        b1 = f1.body if f1 else "// Brak"
        b2 = f2.body if f2 else "// Brak"
       
        n1 = f1.name if f1 else "?"
        n2 = f2.name if f2 else "?"
       
        self.mode.set('funcs')
        self.hdr1.config(text=f"Funkcja: {n1}")
        self.hdr2.config(text=f"Funkcja: {n2}")
        self.worker.start(b1.splitlines(), b2.splitlines())
        self._check_result()
       
    def _cmp_setup(self) -> None:
        f1 = self.analyzer1.setup_func
        f2 = self.analyzer2.setup_func
       
        b1 = f1.body if f1 else "// Brak setup()"
        b2 = f2.body if f2 else "// Brak setup()"
       
        self.hdr1.config(text=f"setup() - {self._file1}")
        self.hdr2.config(text=f"setup() - {self._file2}")
        self.worker.start(b1.splitlines(), b2.splitlines())
        self._check_result()
       
    def _cmp_loop(self) -> None:
        f1 = self.analyzer1.loop_func
        f2 = self.analyzer2.loop_func
       
        b1 = f1.body if f1 else "// Brak loop()"
        b2 = f2.body if f2 else "// Brak loop()"
       
        self.hdr1.config(text=f"loop() - {self._file1}")
        self.hdr2.config(text=f"loop() - {self._file2}")
        self.worker.start(b1.splitlines(), b2.splitlines())
        self._check_result()
       
    def _check_result(self) -> None:
        res = self.worker.get()
        if not res:
            self.after(50, self._check_result)
            return
           
        if res['status'] != 'done':
            self.status.config(text=f"Błąd: {res.get('error', 'Anulowano')}")
            return
           
        self._display(res)
       
        adds = sum(1 for t in res['t2'] if t == 'add')
        dels = sum(1 for t in res['t1'] if t == 'del')
        mods = sum(1 for t in res['t1'] if t == 'mod')
       
        self.status.config(text=f"✓ Podobieństwo: {res['ratio']*100:.1f}%")
       
        self.stats.config(state='normal')
        self.stats.delete('1.0', 'end')
        self.stats.insert('1.0', f"➕ Dodane: {adds}\n➖ Usunięte: {dels}\n📝 Zmienione: {mods}")
        self.stats.config(state='disabled')
       
    def _display(self, res: Dict[str, Any]) -> None:
        was_edit = self.edit_mode.get()
       
        for t in [self.text1, self.text2]:
            t.config(state='normal')
            t.delete('1.0', 'end')
           
        tag_map = {'add': 'add', 'del': 'del', 'mod': 'mod', 'empty': 'empty'}
       
        for l1, l2, t1, t2 in zip(res['s1'], res['s2'], res['t1'], res['t2']):
            start1 = self.text1.index('end-1c')
            self.text1.insert('end', l1 + '\n')
            if t1 != 'eq':
                self.text1.tag_add(tag_map.get(t1, 'empty'), start1, 'end-1c')
               
            start2 = self.text2.index('end-1c')
            self.text2.insert('end', l2 + '\n')
            if t2 != 'eq':
                self.text2.tag_add(tag_map.get(t2, 'empty'), start2, 'end-1c')
               
        if not was_edit:
            self.text1.config(state='disabled')
            self.text2.config(state='disabled')

        # Każde nowe porównanie zaczynamy od początku obu widoków.
        # Zapobiega to sytuacji, w której po zmianie trybu użytkownik
        # pozostaje na pozycji przewijania z poprzedniego wyniku.
        self.text1.yview_moveto(0.0)
        self.text2.yview_moveto(0.0)
           
        self.lnums1.redraw()
        self.lnums2.redraw()
       
    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        self.configure(bg=theme['bg'])
        self._setup_tags()
        for t in [self.text1, self.text2]:
            t.update_theme(theme)
        self.lnums1.update_theme(theme)
        self.lnums2.update_theme(theme)


# ============================================================================
# PANEL ANALIZY (bez zmian)
# ============================================================================

class DiffWorker:
    """Asynchroniczny worker diff z ochroną przed starymi wynikami.

    Każde wywołanie ``start()`` otrzymuje własny numer zadania. Jeśli użytkownik
    szybko zmieni tryb porównania (np. pliki -> setup -> loop), wynik starszego
    wątku jest ignorowany i nie może nadpisać nowszego widoku.
    """

    def __init__(self):
        self.queue = queue.Queue()
        self._job_id = 0
        self._lock = threading.Lock()

    def start(self, lines1: List[str], lines2: List[str]) -> None:
        with self._lock:
            self._job_id += 1
            job_id = self._job_id

        # Usuwamy niewykorzystane wyniki poprzednich zadań.
        try:
            while True:
                self.queue.get_nowait()
        except queue.Empty:
            pass

        threading.Thread(
            target=self._work,
            args=(job_id, lines1, lines2),
            daemon=True,
        ).start()

    def _is_current(self, job_id: int) -> bool:
        with self._lock:
            return job_id == self._job_id

    def _work(self, job_id: int, lines1: List[str], lines2: List[str]) -> None:
        try:
            matcher = difflib.SequenceMatcher(None, lines1, lines2, autojunk=False)

            s1: List[str] = []
            s2: List[str] = []
            t1: List[str] = []
            t2: List[str] = []

            for tag, i1, i2, j1, j2 in matcher.get_opcodes():
                if not self._is_current(job_id):
                    return

                if tag == 'equal':
                    for k in range(i2 - i1):
                        s1.append(lines1[i1 + k].rstrip("\n"))
                        s2.append(lines2[j1 + k].rstrip("\n"))
                        t1.append('eq')
                        t2.append('eq')

                elif tag == 'delete':
                    for i in range(i1, i2):
                        s1.append(lines1[i].rstrip("\n"))
                        s2.append('')
                        t1.append('del')
                        t2.append('empty')

                elif tag == 'insert':
                    for j in range(j1, j2):
                        s1.append('')
                        s2.append(lines2[j].rstrip("\n"))
                        t1.append('empty')
                        t2.append('add')

                elif tag == 'replace':
                    left_len = i2 - i1
                    right_len = j2 - j1
                    maxl = max(left_len, right_len)

                    for k in range(maxl):
                        left_line = lines1[i1 + k].rstrip("\n") if k < left_len else ''
                        right_line = lines2[j1 + k].rstrip("\n") if k < right_len else ''

                        s1.append(left_line)
                        s2.append(right_line)

                        t1.append('mod' if k < left_len else 'empty')
                        t2.append('mod' if k < right_len else 'empty')

            if not self._is_current(job_id):
                return

            self.queue.put({
                'status': 'done',
                'job_id': job_id,
                's1': s1, 's2': s2,
                't1': t1, 't2': t2,
                'ratio': matcher.ratio()
            })

        except Exception as e:
            try:
                logger.error(f"Błąd w DiffWorker: {e}", exc_info=True)
            except Exception:
                print("Błąd w DiffWorker:", e)

            if self._is_current(job_id):
                self.queue.put({'status': 'error', 'job_id': job_id, 'error': str(e)})

    def get(self) -> Optional[Dict[str, Any]]:
        """Zwraca wyłącznie wynik najnowszego zadania."""
        while True:
            try:
                result = self.queue.get_nowait()
            except queue.Empty:
                return None

            if result.get('job_id') == self._job_id:
                return result


# ============================================================================
# WIDOK PORÓWNANIA (bez zmian)
# ============================================================================