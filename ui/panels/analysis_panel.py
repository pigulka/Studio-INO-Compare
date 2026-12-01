#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.panels.analysis_panel."""

from core.safe import swallow
from analyzers.advanced_validator import AdvancedValidator
import tkinter as tk
from tkinter import ttk
from typing import Dict, Tuple

from analyzers.syntax_validator import SyntaxValidator

from analyzers.code_analyzer import CodeAnalyzer
from core.constants import MEMORY
from core.config import SettingsManager

class AnalysisPanel(tk.Frame):
    def __init__(self, parent, theme: Dict[str, str], settings: SettingsManager):
        super().__init__(parent, bg=theme['bg'])
        self.theme = theme
        self.settings = settings
        self.analyzer = CodeAnalyzer(settings.get('platform', 'AVR'))
        self.validator = SyntaxValidator()
        self.goto_cb = None
        self._code = ""
        self._build()
       
    def _build(self) -> None:
        """FIX35: nagłówek + wybór sekcji (zamiast 9 ściśniętych zakładek)."""
        from ui.theme import Fonts
        t = self.theme
        self.configure(bg=t['bg2'])
        hdr = tk.Frame(self, bg=t['bg2'])
        hdr.pack(fill='x', padx=12, pady=(10, 6))
        self._hdr = hdr
        self._hdr_title = tk.Label(hdr, text="ANALIZA", bg=t['bg2'], fg=t['fg3'], font=Fonts.ui(8, "bold"))
        self._hdr_title.pack(side='left')

        self.section_var = tk.StringVar(value="")
        self.section_btn = tk.Menubutton(hdr, textvariable=self.section_var, bg=t['surface_hi'], fg=t['fg'],
                                         activebackground=t['border_hi'], activeforeground=t['fg'],
                                         relief='flat', bd=0, padx=10, pady=3, font=Fonts.ui(9, "bold"),
                                         cursor="hand2", indicatoron=False, direction='below')
        self.section_btn.pack(side='right')
        self.section_menu = tk.Menu(self.section_btn, tearoff=0)
        self.section_btn.configure(menu=self.section_menu)

        self.hint_lbl = tk.Label(self, text="Dwuklik na pozycji przenosi do linii w kodzie.",
                                 bg=t['bg2'], fg=t['fg3'], font=Fonts.ui(8), anchor='w', padx=12)
        self.hint_lbl.pack(fill='x', pady=(0, 4))

        style = ttk.Style(self)
        style.layout("Inspector.TNotebook.Tab", [])
        style.configure("Inspector.TNotebook", background=t['bg2'], borderwidth=0, tabmargins=0)
        self.nb = ttk.Notebook(self, style="Inspector.TNotebook")
        self.nb.pack(fill='both', expand=True)
        self._build_advanced_validation()
        self._build_functions()
        self._build_pins()
        self._build_variables()
        self._build_structs()
        self._build_arrays()
        self._build_files()
        self._build_memory()
        self._build_validation()

        self._section_names = {}
        import re as _re
        for tab_id in self.nb.tabs():
            raw = self.nb.tab(tab_id, "text")
            name = _re.sub(r"^[^\wĄ-żA-Za-z]+", "", raw).strip() or raw
            name = {"PIN": "Piny", "Struct": "Struktury", "Memory": "Pamięć"}.get(name, name)
            self._section_names[tab_id] = name
            self.section_menu.add_command(label=name, command=lambda tid=tab_id: self.show_section(tid))
        # domyślnie: Funkcje
        for tab_id, name in self._section_names.items():
            if name == "Funkcje":
                self.show_section(tab_id)
                break

    def _tree(self, parent: tk.Frame, cols: Tuple[str, ...],
              widths: Tuple[int, ...]) -> ttk.Treeview:
        frame = tk.Frame(parent, bg=self.theme['bg'])
        frame.pack(fill='both', expand=True, padx=3, pady=3)
       
        tree = ttk.Treeview(frame, columns=cols, show='headings', height=8)
        for c, w in zip(cols, widths):
            tree.heading(c, text=c)
            tree.column(c, width=w, anchor='w')
           
        scroll = ttk.Scrollbar(frame, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        tree.pack(fill='both', expand=True)
        return tree
       
    def _build_functions(self) -> None:
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
        self.func_tree = self._tree(frame, ('Typ', 'Nazwa', 'Parametry', 'Linie'),
                                    (52, 96, 90, 52))
        self.func_tree.bind('<Double-1>', self._on_func)
        self.nb.add(frame, text="📋 Funkcje")
       
    def _build_pins(self) -> None:
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
       
        sum_frame = tk.Frame(frame, bg=self.theme['info_bg'])
        sum_frame.pack(fill='x', padx=5, pady=5)
       
        self.pin_sum = tk.Label(sum_frame, text="📌 Piny: -",
                                bg=self.theme['info_bg'], fg=self.theme['info_fg'],
                                font=('Consolas', 9), anchor='w', padx=10, pady=5)
        self.pin_sum.pack(fill='x')
       
        tk.Label(frame, text="📝 Definicje pinów (#define):",
                bg=self.theme['bg'], fg=self.theme['fg'],
                font=('Segoe UI', 9, 'bold')).pack(fill='x', padx=5, pady=(5,2))
       
        self.define_tree = self._tree(frame, ('Nazwa', 'Wartość', 'Linia'), (100, 60, 50))
        self.define_tree.bind('<Double-1>', self._on_define)
       
        tk.Label(frame, text="🔧 Użycie pinów:",
                bg=self.theme['bg'], fg=self.theme['fg'],
                font=('Segoe UI', 9, 'bold')).pack(fill='x', padx=5, pady=(10,2))
       
        self.pin_tree = self._tree(frame, ('Pin', 'Tryb', 'Użycie', 'Linia', 'Kontekst'),
                                   (80, 80, 100, 50, 80))
        self.pin_tree.bind('<Double-1>', self._on_pin)
       
        self.nb.add(frame, text="📌 PIN")
       
    def _build_variables(self) -> None:
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
       
        paned = ttk.PanedWindow(frame, orient='vertical')
        paned.pack(fill='both', expand=True)
       
        gf = tk.Frame(paned, bg=self.theme['bg'])
        tk.Label(gf, text="🌍 Zmienne globalne",
                bg=self.theme['bg2'], fg=self.theme['fg'],
                font=('Segoe UI', 9, 'bold')).pack(fill='x')
        self.glob_tree = self._tree(gf, ('Typ', 'Nazwa', 'Wartość', 'Bajty', 'Linia'),
                                    (60, 80, 100, 40, 40))
        self.glob_tree.bind('<Double-1>', lambda e: self._on_var(self.glob_tree))
        paned.add(gf, weight=1)
       
        lf = tk.Frame(paned, bg=self.theme['bg'])
        tk.Label(lf, text="📍 Zmienne lokalne",
                bg=self.theme['bg2'], fg=self.theme['fg'],
                font=('Segoe UI', 9, 'bold')).pack(fill='x')
        self.loc_tree = self._tree(lf, ('Typ', 'Nazwa', 'Funkcja', 'Linia'),
                                   (60, 80, 80, 40))
        self.loc_tree.bind('<Double-1>', lambda e: self._on_var(self.loc_tree))
        paned.add(lf, weight=1)
       
        self.nb.add(frame, text="📊 Zmienne")
       
    def _build_structs(self) -> None:
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
        self.struct_tree = self._tree(frame, ('Nazwa', 'Pola', 'Bajty', 'Linia'),
                                      (100, 150, 50, 50))
        self.struct_tree.bind('<Double-1>', self._on_struct)
        self.nb.add(frame, text="🏗️ Struct")
       
    def _build_arrays(self) -> None:
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
        self.arr_tree = self._tree(frame, ('Typ', 'Nazwa', 'Rozmiar', 'Bajty', 'Scope', 'Linia'),
                                   (50, 80, 50, 50, 70, 40))
        self.arr_tree.bind('<Double-1>', self._on_arr)
        self.nb.add(frame, text="📐 Tablice")
       
    def _build_files(self) -> None:
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
       
        tk.Label(frame, text="📁 Pliki projektu (.h, .cpp):",
                bg=self.theme['bg2'], fg=self.theme['fg'],
                font=('Segoe UI', 9, 'bold')).pack(fill='x')
        self.proj_tree = self._tree(frame, ('Nazwa', 'Linia'), (180, 50))
        self.proj_tree.bind('<Double-1>', self._on_file)
       
        tk.Label(frame, text="📚 Biblioteki zewnętrzne:",
                bg=self.theme['bg2'], fg=self.theme['fg'],
                font=('Segoe UI', 9, 'bold')).pack(fill='x', pady=(10,0))
        self.lib_tree = self._tree(frame, ('Nazwa', 'Linia'), (180, 50))
        self.lib_tree.bind('<Double-1>', self._on_lib)
       
        self.nb.add(frame, text="📁 Pliki")
       
    def _build_memory(self) -> None:
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
       
        pf = tk.LabelFrame(frame, text="🖥️ Platforma",
                           bg=self.theme['bg'], fg=self.theme['fg'])
        pf.pack(fill='x', padx=5, pady=5)
       
        self.plat_var = tk.StringVar(value=self.settings.get('platform', 'AVR'))
        for name, val in [('UNO/Nano', 'AVR'), ('Mega', 'AVR_MEGA'),
                          ('ESP8266', 'ESP8266'), ('ESP32', 'ESP32')]:
            tk.Radiobutton(pf, text=name, variable=self.plat_var, value=val,
                          bg=self.theme['bg'], fg=self.theme['fg'],
                          selectcolor=self.theme['bg'],
                          command=self._on_plat).pack(anchor='w', padx=5)
       
        self.mem_text = tk.Text(frame, bg=self.theme['bg'], fg=self.theme['fg'],
                                height=6, font=('Consolas', 9), state='disabled')
        self.mem_text.pack(fill='x', padx=5, pady=5)
       
        pf2 = tk.Frame(frame, bg=self.theme['bg'])
        pf2.pack(fill='x', padx=5, pady=5)
       
        tk.Label(pf2, text="RAM:", bg=self.theme['bg'],
                fg=self.theme['fg']).grid(row=0, column=0)
        self.ram_prog = ttk.Progressbar(pf2, length=130, mode='determinate')
        self.ram_prog.grid(row=0, column=1, padx=5)
        self.ram_lbl = tk.Label(pf2, text="0%", bg=self.theme['bg'],
                               fg=self.theme['fg'], width=6)
        self.ram_lbl.grid(row=0, column=2)
       
        tk.Label(pf2, text="Flash:", bg=self.theme['bg'],
                fg=self.theme['fg']).grid(row=1, column=0)
        self.flash_prog = ttk.Progressbar(pf2, length=130, mode='determinate')
        self.flash_prog.grid(row=1, column=1, padx=5)
        self.flash_lbl = tk.Label(pf2, text="0%", bg=self.theme['bg'],
                                 fg=self.theme['fg'], width=6)
        self.flash_lbl.grid(row=1, column=2)
       
        self.nb.add(frame, text="💾 Memory")
       
    def _build_validation(self) -> None:
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
       
        btn_frame = tk.Frame(frame, bg=self.theme['bg'])
        btn_frame.pack(fill='x', padx=5, pady=5)
       
        tk.Button(btn_frame, text="🔍 Sprawdź składnię",
                 bg=self.theme['button'], fg=self.theme['button_fg'],
                 relief='flat', command=self._validate_code).pack(side='left', padx=5)
       
        self.valid_status = tk.Label(btn_frame, text="",
                                    bg=self.theme['bg'], fg=self.theme['fg'])
        self.valid_status.pack(side='left', padx=10)
       
        tk.Label(frame, text="❌ Błędy:",
                bg=self.theme['bg2'], fg=self.theme['error_fg'],
                font=('Segoe UI', 9, 'bold')).pack(fill='x', padx=5, pady=(10,2))
       
        self.error_tree = self._tree(frame, ('Linia', 'Opis'), (50, 250))
        self.error_tree.bind('<Double-1>', self._on_error)
       
        tk.Label(frame, text="⚠️ Ostrzeżenia:",
                bg=self.theme['bg2'], fg=self.theme['warn_fg'],
                font=('Segoe UI', 9, 'bold')).pack(fill='x', padx=5, pady=(10,2))
       
        self.warn_tree = self._tree(frame, ('Linia', 'Opis'), (50, 250))
        self.warn_tree.bind('<Double-1>', self._on_warning)
       
        self.nb.add(frame, text="✓ Walidacja")
       
    def _validate_code(self) -> None:
        if hasattr(self, '_code'):
            fqbn = self.settings.get('default_fqbn', 'esp32:esp32:esp32')
            is_valid = self.validator.validate(self._code, fqbn=fqbn)
           
            if is_valid and not self.validator.warnings:
                self.valid_status.config(text="✓ Kod OK", fg=self.theme['info_fg'])
            elif is_valid:
                self.valid_status.config(
                    text=f"⚠️ {len(self.validator.warnings)} ostrzeżeń",
                    fg=self.theme['warn_fg'])
            else:
                self.valid_status.config(
                    text=f"❌ {len(self.validator.errors)} błędów",
                    fg=self.theme['error_fg'])
           
            self.error_tree.delete(*self.error_tree.get_children())
            for err in self.validator.errors:
                self.error_tree.insert('', 'end', values=(
                    err.line if err.line > 0 else '-', err.message))
               
            self.warn_tree.delete(*self.warn_tree.get_children())
            for warn in self.validator.warnings:
                self.warn_tree.insert('', 'end', values=(warn.line, warn.message))
               
    def _goto_value(self, value) -> None:
        """Bezpiecznie przekazuje numer linii do głównego edytora."""
        if not self.goto_cb:
            return
        try:
            line = int(str(value).strip())
        except (TypeError, ValueError):
            return
        if line > 0:
            self.goto_cb(line)

    def _on_error(self, e) -> None:
        sel = self.error_tree.selection()
        if sel:
            vals = self.error_tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[0])

    def _on_warning(self, e) -> None:
        sel = self.warn_tree.selection()
        if sel:
            vals = self.warn_tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[0])

    def _on_plat(self) -> None:
        self.analyzer.platform = self.plat_var.get()
        self.settings.set('platform', self.plat_var.get())
        if hasattr(self, '_code'):
            self.analyze(self._code)

    def _on_func(self, e) -> None:
        sel = self.func_tree.selection()
        if sel:
            vals = self.func_tree.item(sel[0])['values']
            if vals:
                self._goto_value(str(vals[3]).split('-')[0])

    def _on_define(self, e) -> None:
        sel = self.define_tree.selection()
        if sel:
            vals = self.define_tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[2])

    def _on_pin(self, e) -> None:
        sel = self.pin_tree.selection()
        if sel:
            vals = self.pin_tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[3])

    def _on_var(self, tree: ttk.Treeview) -> None:
        sel = tree.selection()
        if sel:
            vals = tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[-1])

    def _on_struct(self, e) -> None:
        sel = self.struct_tree.selection()
        if sel:
            vals = self.struct_tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[3])

    def _on_arr(self, e) -> None:
        sel = self.arr_tree.selection()
        if sel:
            vals = self.arr_tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[5])

    def _on_file(self, e) -> None:
        sel = self.proj_tree.selection()
        if sel:
            vals = self.proj_tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[1])

    def _on_lib(self, e) -> None:
        sel = self.lib_tree.selection()
        if sel:
            vals = self.lib_tree.item(sel[0])['values']
            if vals:
                self._goto_value(vals[1])

    def analyze(self, code: str) -> None:
        self._code = code
        self.analyzer.analyze(code)
        a = self.analyzer
       
        self.func_tree.delete(*self.func_tree.get_children())
        for f in a.functions:
            self.func_tree.insert('', 'end', values=(
                f.return_type, f.name, f.parameters or '()',
                f'{f.start_line}-{f.end_line}'
            ))
           
        self.pin_sum.config(text=a.pins_summary())
       
        self.define_tree.delete(*self.define_tree.get_children())
        for d in a.defines:
            if d.value.isdigit():
                self.define_tree.insert('', 'end', values=(d.name, d.value, d.line))
               
        self.pin_tree.delete(*self.pin_tree.get_children())
        for p in a.pins:
            self.pin_tree.insert('', 'end', values=(
                p.pin_name, p.mode, p.usage, p.line, p.context
            ))
           
        self.glob_tree.delete(*self.glob_tree.get_children())
        for v in a.global_vars:
            self.glob_tree.insert('', 'end', values=(
                v.var_type, v.name, v.value, v.size_bytes, v.line
            ))
           
        self.loc_tree.delete(*self.loc_tree.get_children())
        for v in a.local_vars:
            self.loc_tree.insert('', 'end', values=(
                v.var_type, v.name, v.scope, v.line
            ))
           
        self.struct_tree.delete(*self.struct_tree.get_children())
        for s in a.structs:
            members = ', '.join(f"{t} {n}" for t, n in s.members[:3])
            if len(s.members) > 3:
                members += "..."
            self.struct_tree.insert('', 'end', values=(
                s.name, members, s.size_bytes, s.start_line
            ))
           
        self.arr_tree.delete(*self.arr_tree.get_children())
        for arr in a.arrays:
            self.arr_tree.insert('', 'end', values=(
                arr.arr_type, arr.name, arr.size, arr.size_bytes, arr.scope, arr.line
            ))
           
        self.proj_tree.delete(*self.proj_tree.get_children())
        self.lib_tree.delete(*self.lib_tree.get_children())
        for lib in a.libraries:
            if lib.is_local:
                self.proj_tree.insert('', 'end', values=(lib.name, lib.line))
            else:
                self.lib_tree.insert('', 'end', values=(lib.name, lib.line))
               
        self.mem_text.config(state='normal')
        self.mem_text.delete('1.0', 'end')
       
        plat = MEMORY.get(a.platform, MEMORY['AVR'])
        self.mem_text.insert('1.0', f"🖥️ {plat['name']}\n\n{a.memory_summary()}")
        self.mem_text.config(state='disabled')
       
        if a.memory:
            ram_pct = a.memory.used_ram / a.memory.total_ram * 100 if a.memory.total_ram else 0
            flash_pct = a.memory.used_flash / a.memory.total_flash * 100 if a.memory.total_flash else 0
           
            self.ram_prog['value'] = min(ram_pct, 100)
            self.flash_prog['value'] = min(flash_pct, 100)
            self.ram_lbl.config(text=f'{ram_pct:.1f}%',
                               fg=self.theme['error_fg'] if ram_pct > 80 else self.theme['fg'])
            self.flash_lbl.config(text=f'{flash_pct:.1f}%')
           
        self._validate_code()
           
    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        t = theme
        try:
            self.configure(bg=t['bg2'])
            self._hdr.configure(bg=t['bg2'])
            self._hdr_title.configure(bg=t['bg2'], fg=t['fg3'])
            self.hint_lbl.configure(bg=t['bg2'], fg=t['fg3'])
            self.section_btn.configure(bg=t['surface_hi'], fg=t['fg'], activebackground=t['border_hi'])
            ttk.Style(self).configure("Inspector.TNotebook", background=t['bg2'])
        except Exception:
            swallow('analysis_panel')

    def _build_advanced_validation(self):
        """Buduje zakładkę zaawansowanej walidacji"""
        frame = tk.Frame(self.nb, bg=self.theme['bg'])
    
        # Górny pasek z przyciskami
        btn_frame = tk.Frame(frame, bg=self.theme['bg2'])
        btn_frame.pack(fill='x', padx=5, pady=5)
    
        self.advanced_btn = tk.Button(
            btn_frame, 
            text="🔬 Uruchom zaawansowaną walidację",
            command=self._run_advanced_validation,
            bg=self.theme['accent'],
            fg='white',
            relief='flat',
            padx=10,
            pady=5
        )
        self.advanced_btn.pack(side='left', padx=5)
    
        # Status walidacji
        self.advanced_status = tk.Label(
            btn_frame,
            text="Gotowy",
            bg=self.theme['bg2'],
            fg=self.theme['fg2'],
            font=('Segoe UI', 9)
        )
        self.advanced_status.pack(side='right', padx=10)
    
        # Panel z wynikami
        results_frame = tk.Frame(frame, bg=self.theme['bg'])
        results_frame.pack(fill='both', expand=True, padx=5, pady=5)
    
        # Drzewo błędów
        tk.Label(results_frame, text="❌ BŁĘDY KRYTYCZNE:",
                 bg=self.theme['bg2'], fg=self.theme['error_fg'],
                 font=('Segoe UI', 9, 'bold')).pack(fill='x', pady=(5,2))
    
        self.advanced_error_tree = ttk.Treeview(
            results_frame, 
            columns=("linia", "opis"), 
            show='headings', 
            height=5
        )
        self.advanced_error_tree.heading("linia", text="Linia")
        self.advanced_error_tree.heading("opis", text="Opis błędu")
        self.advanced_error_tree.column("linia", width=60, anchor='center')
        self.advanced_error_tree.column("opis", width=400)
        self.advanced_error_tree.pack(fill='both', expand=True, pady=(0,5))
        self.advanced_error_tree.bind('<Double-1>', self._on_advanced_error)
    
        # Drzewo ostrzeżeń
        tk.Label(results_frame, text="⚠️ OSTRZEŻENIA I SUGESTIE:",
                 bg=self.theme['bg2'], fg=self.theme['warn_fg'],
                 font=('Segoe UI', 9, 'bold')).pack(fill='x', pady=(5,2))
    
        self.advanced_warn_tree = ttk.Treeview(
            results_frame, 
            columns=("linia", "opis"), 
            show='headings', 
            height=8
        )
        self.advanced_warn_tree.heading("linia", text="Linia")
        self.advanced_warn_tree.heading("opis", text="Opis ostrzeżenia")
        self.advanced_warn_tree.column("linia", width=60, anchor='center')
        self.advanced_warn_tree.column("opis", width=400)
        self.advanced_warn_tree.pack(fill='both', expand=True, pady=(0,5))
        self.advanced_warn_tree.bind('<Double-1>', self._on_advanced_warning)
    
        # Ramka z podsumowaniem
        summary_frame = tk.Frame(frame, bg=self.theme['bg2'], height=60)
        summary_frame.pack(fill='x', padx=5, pady=5)
        summary_frame.pack_propagate(False)
    
        self.advanced_summary = tk.Text(
            summary_frame,
            bg=self.theme['bg2'],
            fg=self.theme['fg'],
            font=('Consolas', 9),
            height=3,
            wrap='word',
            relief='flat'
        )
        self.advanced_summary.pack(fill='both', expand=True, padx=5, pady=5)
    
        self.nb.add(frame, text="🔬 Zaawansowana")

    def _run_advanced_validation(self):
        """Uruchamia zaawansowaną walidację"""
        if not hasattr(self, '_code') or not self._code:
            self.advanced_status.config(text="❌ Brak kodu do analizy")
            return
    
        try:
            self.advanced_status.config(text="⏳ Analizowanie...")
            self.advanced_btn.config(state='disabled')
            self.update_idletasks()
        
            # Pobierz platformę z ustawień
            platform = self.settings.get('platform', 'AVR')
        
            # Utwórz i uruchom walidator
            validator = AdvancedValidator()
            is_valid = validator.validate(self._code, platform)
        
            # Wyczyść stare wyniki
            for tree in [self.advanced_error_tree, self.advanced_warn_tree]:
                for item in tree.get_children():
                    tree.delete(item)
        
            # Wypełnij błędami
            for err in validator.errors:
                self.advanced_error_tree.insert('', 'end', values=(err.line, err.message))
        
            # Wypełnij ostrzeżeniami
            for warn in validator.warnings:
                self.advanced_warn_tree.insert('', 'end', values=(warn.line, warn.message))
        
            # Aktualizuj podsumowanie
            self.advanced_summary.delete('1.0', 'end')
        
            if not validator.errors and not validator.warnings:
                self.advanced_summary.insert('1.0', "✅ Kod nie zawiera błędów ani ostrzeżeń!")
                self.advanced_status.config(text="✅ Walidacja zakończona - kod OK")
            else:
                summary = f"📊 Znaleziono: {len(validator.errors)} błędów, {len(validator.warnings)} ostrzeżeń"
                self.advanced_summary.insert('1.0', summary)
            
                if validator.errors:
                    self.advanced_status.config(text=f"❌ Znaleziono {len(validator.errors)} błędów")
                else:
                    self.advanced_status.config(text=f"⚠️ Znaleziono {len(validator.warnings)} ostrzeżeń")
        
        except Exception as e:
            self.advanced_status.config(text=f"❌ Błąd: {str(e)[:50]}")
            import traceback
            traceback.print_exc()
        finally:
            self.advanced_btn.config(state='normal')

    def _on_advanced_error(self, event):
        """Przejdź do linii z błędem."""
        sel = self.advanced_error_tree.selection()
        if sel:
            item = self.advanced_error_tree.item(sel[0])
            values = item.get('values', ())
            if values:
                self._goto_value(values[0])

    def _on_advanced_warning(self, event):
        """Przejdź do linii z ostrzeżeniem."""
        sel = self.advanced_warn_tree.selection()
        if sel:
            item = self.advanced_warn_tree.item(sel[0])
            values = item.get('values', ())
            if values:
                self._goto_value(values[0])


# ============================================================================
# DIALOG ZNAJDŹ/ZAMIEŃ (bez zmian)
# ============================================================================

    def show_section(self, tab_id) -> None:
        try:
            self.nb.select(tab_id)
            self.section_var.set(f"{self._section_names.get(str(tab_id), '')}  ▾")
        except Exception:
            swallow('analysis_panel')
