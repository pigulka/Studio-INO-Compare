#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.panels.serial_monitor."""

from core.safe import swallow
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText
import os
import json
import threading
import queue
import time
from datetime import datetime
try:
    import serial.tools.list_ports
    import serial
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False
    # symulacja dla environment gdzie brak pyserial
    serial = None

from core.config import Config
from core.logger import logger
from core.port_diagnostics import scan_windows_usb_serial_issues, format_port_issue

class SerialMonitorTab(tk.Frame):
    """💥 NAJLEPSZY MONITOR PORTU SZEREGOWEGO NA ŚWIECIE 💥"""
    
    # Dostępne prędkości transmisji
    BAUDRATES = [300, 600, 1200, 2400, 4800, 9600, 14400, 19200, 28800, 31250,
                 38400, 57600, 74880, 115200, 128000, 153600, 230400, 250000, 
                 256000, 460800, 500000, 512000, 921600, 1000000, 1500000, 2000000]
    
    def __init__(self, parent, theme: dict, settings, editor_ref):
        super().__init__(parent, bg=theme['bg'])
        self.parent = parent
        self.theme = theme
        self.settings = settings
        self.editor_ref = editor_ref
        self.serial_port = None
        self.is_connected = False
        self.reader_thread = None
        self.reader_running = False
        
        # Ustawienia wyświetlania
        self.auto_scroll = True
        self.auto_scroll_var = tk.BooleanVar(value=True)  # musi być zgodne
        self.timestamp = False
        self.hex_mode = False
        self.show_ascii_table = False
        self.word_wrap = True
        self.show_line_numbers = True
        self.filter_text = ""
        self.highlight_text = ""
        self.pause_display = False
        self.log_to_file = False
        self.log_file = None
        self.line_ending = '\\r\\n'  # DODAJ TĘ LINIĘ - domyślnie Windows
        
        # Historia i bufory
        self.command_history = []
        self.history_pos = -1
        self.display_buffer = []
        self.max_buffer_lines = 10000
        self.bookmarks = []  # zakładki w danych
        self.macros = {}  # makra do szybkiego wysyłania
        
        # Statystyki
        self.bytes_received = 0
        self.bytes_sent = 0
        self.start_time = None
        self.line_count = 0
        
        self._build_ui()
        self._load_settings()
        self._scan_ports()
        self._load_macros()
        
    def _build_ui(self):
        """Buduje ZAJEBISTY interfejs monitora"""
        
        # ===================== GŁÓWNY PANEL Z KARTAMI =====================
        self.main_notebook = ttk.Notebook(self)
        self.main_notebook.pack(fill='both', expand=True, padx=2, pady=2)
        
        # ===== KARTA 1: MONITOR =====
        monitor_frame = tk.Frame(self.main_notebook, bg=self.theme['bg'])
        self.main_notebook.add(monitor_frame, text="📟 Monitor")
        
        # ----- Górny pasek narzędzi -----
        toolbar = tk.Frame(monitor_frame, bg=self.theme['bg2'], height=35)
        toolbar.pack(fill='x')
        toolbar.pack_propagate(False)
        
        # Przyciski szybkiego łącza
        self.connect_btn = self._create_tool_button(toolbar, "🔌 Połącz", self._toggle_connection, 
                                                    bg=self.theme['accent'])
        self.connect_btn.pack(side='left', padx=2, pady=4)
        
        self.refresh_btn = self._create_tool_button(toolbar, "⟳ Skanuj", lambda: self._scan_ports(show_diagnostics=True))
        self.refresh_btn.pack(side='left', padx=2, pady=4)
        
        tk.Frame(toolbar, width=2, bg=self.theme['border']).pack(side='left', fill='y', padx=5, pady=4)
        
        # Port
        tk.Label(toolbar, text="Port:", bg=self.theme['bg2'], fg=self.theme['fg']).pack(side='left', padx=(5,2))
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(toolbar, textvariable=self.port_var, values=[], width=12)
        self.port_combo.pack(side='left', padx=2)
        self.port_combo.bind('<Button-1>', lambda e: self._scan_ports())
        
        # Baud rate
        tk.Label(toolbar, text="Baud:", bg=self.theme['bg2'], fg=self.theme['fg']).pack(side='left', padx=(10,2))
        self.baud_var = tk.StringVar(value="115200")
        self.baud_combo = ttk.Combobox(toolbar, textvariable=self.baud_var,
                                       values=self.BAUDRATES, width=8)
        self.baud_combo.pack(side='left', padx=2)
        self.baud_combo.bind('<MouseWheel>', lambda e: 'break')  # blokada scrolla
        
        # Przycisk zaawansowanych ustawień
        self.adv_btn = self._create_tool_button(toolbar, "⚙️", self._toggle_advanced, width=3)
        self.adv_btn.pack(side='left', padx=2)
        
        # ----- Panel zaawansowany (domyślnie ukryty) -----
        self.advanced_frame = tk.Frame(monitor_frame, bg=self.theme['bg2'], height=80)
        self.advanced_frame.pack(fill='x', padx=5, pady=2)
        self.advanced_frame.pack_forget()  # ukryj na start
        
        # Lewa kolumna zaawansowanych ustawień
        left_adv = tk.Frame(self.advanced_frame, bg=self.theme['bg2'])
        left_adv.pack(side='left', fill='both', expand=True, padx=5, pady=5)
        
        # Bity danych
        row1 = tk.Frame(left_adv, bg=self.theme['bg2'])
        row1.pack(fill='x', pady=2)
        tk.Label(row1, text="Data bits:", bg=self.theme['bg2'], fg=self.theme['fg'], width=10).pack(side='left')
        self.databits_var = tk.StringVar(value="8")
        for val in [5,6,7,8]:
            tk.Radiobutton(row1, text=str(val), variable=self.databits_var, value=str(val),
                          bg=self.theme['bg2'], fg=self.theme['fg'], selectcolor=self.theme['bg2'],
                          activebackground=self.theme['bg2']).pack(side='left', padx=2)
        
        # Bity stopu
        row2 = tk.Frame(left_adv, bg=self.theme['bg2'])
        row2.pack(fill='x', pady=2)
        tk.Label(row2, text="Stop bits:", bg=self.theme['bg2'], fg=self.theme['fg'], width=10).pack(side='left')
        self.stopbits_var = tk.StringVar(value="1")
        for val in [1, 1.5, 2]:
            tk.Radiobutton(row2, text=str(val), variable=self.stopbits_var, value=str(val),
                          bg=self.theme['bg2'], fg=self.theme['fg'], selectcolor=self.theme['bg2'],
                          activebackground=self.theme['bg2']).pack(side='left', padx=2)
        
        # Parzystość
        row3 = tk.Frame(left_adv, bg=self.theme['bg2'])
        row3.pack(fill='x', pady=2)
        tk.Label(row3, text="Parity:", bg=self.theme['bg2'], fg=self.theme['fg'], width=10).pack(side='left')
        self.parity_var = tk.StringVar(value="Brak")
        parities = ['Brak', 'Parzysty', 'Nieparzysty', 'Mark', 'Space']
        self.parity_combo = ttk.Combobox(row3, textvariable=self.parity_var, values=parities, width=10)
        self.parity_combo.pack(side='left', padx=2)
        
        # Prawa kolumna - dodatkowe opcje
        right_adv = tk.Frame(self.advanced_frame, bg=self.theme['bg2'])
        right_adv.pack(side='right', fill='both', expand=True, padx=5, pady=5)
        
        # DTR/RTS
        row4 = tk.Frame(right_adv, bg=self.theme['bg2'])
        row4.pack(fill='x', pady=2)
        self.dtr_var = tk.BooleanVar(value=True)
        tk.Checkbutton(row4, text="DTR (przy połączeniu)", variable=self.dtr_var,
                      bg=self.theme['bg2'], fg=self.theme['fg'], selectcolor=self.theme['bg2']).pack(side='left')
        
        self.rts_var = tk.BooleanVar(value=True)
        tk.Checkbutton(row4, text="RTS (przy połączeniu)", variable=self.rts_var,
                      bg=self.theme['bg2'], fg=self.theme['fg'], selectcolor=self.theme['bg2']).pack(side='left', padx=10)
        
        # Timeout
        row5 = tk.Frame(right_adv, bg=self.theme['bg2'])
        row5.pack(fill='x', pady=2)
        tk.Label(row5, text="Timeout (s):", bg=self.theme['bg2'], fg=self.theme['fg']).pack(side='left')
        self.timeout_var = tk.StringVar(value="0.5")
        tk.Entry(row5, textvariable=self.timeout_var, width=5, bg=self.theme['edit_bg'], 
                fg=self.theme['fg']).pack(side='left', padx=2)
        
        # ----- Panel opcji wyświetlania -----
        display_opts = tk.Frame(monitor_frame, bg=self.theme['bg'])
        display_opts.pack(fill='x', padx=5, pady=2)
        
        # Opcje wyświetlania
        # Auto-scroll
        self.auto_scroll_var = tk.BooleanVar(value=True)
        cb_auto = tk.Checkbutton(
            display_opts, 
            text="📜 Auto-scroll", 
            variable=self.auto_scroll_var,
            bg=self.theme['bg'], 
            fg=self.theme['fg'], 
            selectcolor=self.theme['bg2'],
            command=self._toggle_auto_scroll  # DODAJ OSOBNĄ METODĘ
        )
        cb_auto.pack(side='left', padx=5)
        
        self.timestamp_var = tk.BooleanVar(value=False)
        tk.Checkbutton(display_opts, text="⏱️ Znaczniki czasu", variable=self.timestamp_var,
                      bg=self.theme['bg'], fg=self.theme['fg'], selectcolor=self.theme['bg2'],
                      command=lambda: setattr(self, 'timestamp', self.timestamp_var.get())
                      ).pack(side='left', padx=15)
        
        self.hex_var = tk.BooleanVar(value=False)
        tk.Checkbutton(display_opts, text="🔢 Hex mode", variable=self.hex_var,
                      bg=self.theme['bg'], fg=self.theme['fg'], selectcolor=self.theme['bg2'],
                      command=lambda: setattr(self, 'hex_mode', self.hex_var.get())
                      ).pack(side='left', padx=15)
        
        self.pause_var = tk.BooleanVar(value=False)
        tk.Checkbutton(display_opts, text="⏸️ Pauza", variable=self.pause_var,
                      bg=self.theme['bg'], fg=self.theme['fg'], selectcolor=self.theme['bg2'],
                      command=lambda: setattr(self, 'pause_display', self.pause_var.get())
                      ).pack(side='left', padx=15)
                      
        # Przycisk do przewijania na dół
        self.scroll_down_btn = tk.Button(
            display_opts, 
            text="⬇️", 
            command=self._scroll_to_bottom,
            bg=self.theme['bg2'], 
            fg=self.theme['fg'],
            relief='flat',
            width=3
        )
        self.scroll_down_btn.pack(side='right', padx=2)              
        
        # Przyciski akcji
        self.clear_btn = self._create_tool_button(display_opts, "🧹 Wyczyść", self._clear_display)
        self.clear_btn.pack(side='right', padx=2)
        
        self.save_btn = self._create_tool_button(display_opts, "💾 Zapisz log", self._save_log)
        self.save_btn.pack(side='right', padx=2)
        
        # ----- Panel filtrów -----
        filter_frame = tk.Frame(monitor_frame, bg=self.theme['bg2'])
        filter_frame.pack(fill='x', padx=5, pady=2)
        
        tk.Label(filter_frame, text="🔍 Filtr:", bg=self.theme['bg2'], fg=self.theme['fg']).pack(side='left', padx=5)
        self.filter_entry = tk.Entry(filter_frame, bg=self.theme['edit_bg'], fg=self.theme['fg'],
                                     insertbackground=self.theme['fg'])
        self.filter_entry.pack(side='left', fill='x', expand=True, padx=5, pady=2)
        self.filter_entry.bind('<KeyRelease>', self._apply_filter)
        
        tk.Label(filter_frame, text="✨ Podświetl:", bg=self.theme['bg2'], fg=self.theme['fg']).pack(side='left', padx=(15,5))
        self.highlight_entry = tk.Entry(filter_frame, bg=self.theme['edit_bg'], fg=self.theme['fg'],
                                        insertbackground=self.theme['fg'], width=15)
        self.highlight_entry.pack(side='left', padx=5, pady=2)
        self.highlight_entry.bind('<KeyRelease>', self._apply_highlight)
        
        # ----- OBSZAR WYŚWIETLANIA -----
        display_container = tk.Frame(monitor_frame, bg=self.theme['bg'])
        display_container.pack(fill='both', expand=True, padx=5, pady=5)
        
        # Ramka z numerami linii (opcjonalna)
        self.line_numbers_frame = tk.Frame(display_container, bg=self.theme['bg2'], width=45)
        self.line_numbers_frame.pack(side='left', fill='y')
        self.line_numbers_frame.pack_propagate(False)
        
        self.line_numbers = tk.Text(self.line_numbers_frame, width=5, bg=self.theme['bg2'], 
                                    fg=self.theme['fg2'], font=('Consolas', 9), 
                                    state='disabled', wrap='none', padx=2)
        self.line_numbers.pack(fill='both', expand=True)
        
        # Główne okno wyjściowe
        self.output_text = ScrolledText(
            display_container,
            wrap='word' if self.word_wrap else 'none',
            bg=self.theme.get('edit_bg', '#252526'),
            fg=self.theme['fg'],
            insertbackground=self.theme['fg'],
            font=('Consolas', 10),
            state='normal',
            height=20,
            undo=True,
            maxundo=100
        )
        self.output_text.pack(side='left', fill='both', expand=True)
        
        # DODAJ BINDINGI DLA AUTO-SCROLL
        self.output_text.bind('<MouseWheel>', self._on_mouse_wheel)
        self.output_text.bind('<Button-1>', self._on_click)
        self.output_text.bind('<Key>', self._on_key)
        
        # Konfiguracja tagów
        self._configure_tags()
        
        # Prawy panel statystyk (ukryty domyślnie)
        self.stats_frame = tk.Frame(display_container, bg=self.theme['bg2'], width=200)
        self.stats_frame.pack(side='right', fill='y', padx=(5,0))
        self.stats_frame.pack_propagate(False)
        self.stats_frame.pack_forget()  # ukryj na start
        
        self._build_stats_panel()
        
        # ----- Panel wysyłania -----
        send_panel = tk.Frame(monitor_frame, bg=self.theme['bg'])
        send_panel.pack(fill='x', padx=5, pady=(0,5))
        
        # Etykieta i pole wysyłania
        tk.Label(send_panel, text="📤 Wyślij:", bg=self.theme['bg'], fg=self.theme['fg'],
                font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(0,5))
        
        self.send_entry = tk.Entry(send_panel,
                                   bg=self.theme.get('edit_bg', '#252526'),
                                   fg=self.theme['fg'],
                                   insertbackground=self.theme['fg'],
                                   font=('Consolas', 10))
        self.send_entry.pack(side='left', fill='x', expand=True, padx=(0,5))
        
        # Przyciski wysyłania
        self.send_btn = tk.Button(send_panel, text="Wyślij", command=self._send_data,
                                  bg=self.theme['accent'], fg='white',
                                  relief='flat', padx=15, pady=2)
        self.send_btn.pack(side='left', padx=2)
        
        self.send_newline_btn = tk.Button(send_panel, text="\\n", command=lambda: self._send_data(with_newline=True),
                                          bg=self.theme['bg2'], fg=self.theme['fg'],
                                          relief='flat', padx=8, pady=2)
        self.send_newline_btn.pack(side='left', padx=2)
        
        self.macros_btn = tk.Button(send_panel, text="📋 Makra", command=self._show_macros_menu,
                                    bg=self.theme['bg2'], fg=self.theme['fg'],
                                    relief='flat', padx=8, pady=2)
        self.macros_btn.pack(side='left', padx=2)
        
        # Bindowanie klawiszy
        self.send_entry.bind('<Return>', lambda e: self._send_data())
        self.send_entry.bind('<Shift-Return>', lambda e: self._send_data(with_newline=True))
        self.send_entry.bind('<Up>', self._history_up)
        self.send_entry.bind('<Down>', self._history_down)
        self.send_entry.bind('<Tab>', self._auto_complete)
        
        # ===== KARTA 2: MAKRA =====
        macros_frame = tk.Frame(self.main_notebook, bg=self.theme['bg'])
        self.main_notebook.add(macros_frame, text="📋 Makra")
        self._build_macros_tab(macros_frame)
        
        # ===== KARTA 3: STATYSTYKI =====
        stats_frame = tk.Frame(self.main_notebook, bg=self.theme['bg'])
        self.main_notebook.add(stats_frame, text="📊 Statystyki")
        self._build_stats_tab(stats_frame)
        
        # ===== KARTA 4: ZAKŁADKI =====
        bookmarks_frame = tk.Frame(self.main_notebook, bg=self.theme['bg'])
        self.main_notebook.add(bookmarks_frame, text="🔖 Zakładki")
        self._build_bookmarks_tab(bookmarks_frame)
        
        # ===== KARTA 5: USTAWIENIA =====
        settings_frame = tk.Frame(self.main_notebook, bg=self.theme['bg'])
        self.main_notebook.add(settings_frame, text="⚙️ Ustawienia")
        self._build_settings_tab(settings_frame)
        
        # Status bar
        self.status_bar = tk.Label(self, text="Rozłączony", bg=self.theme.get('status_bg', '#007acc'),
                                   fg='white', anchor='w', padx=5, font=('Segoe UI', 9))
        self.status_bar.pack(fill='x', side='bottom')
        
    def _on_mouse_wheel(self, event):
        """Wyłącza auto-scroll gdy użytkownik scrolluje"""
        self.auto_scroll_var.set(False)
        self.auto_scroll = False

    def _on_click(self, event):
        """Wyłącza auto-scroll gdy użytkownik kliknie"""
        self.auto_scroll_var.set(False)
        self.auto_scroll = False

    def _on_key(self, event):
        """Wyłącza auto-scroll gdy użytkownik użyje klawiszy"""
        # Nie wyłączaj przy strzałkach jeśli to nie jest przewijanie
        if event.keysym not in ['Up', 'Down', 'Left', 'Right', 'Prior', 'Next']:
            return
        self.auto_scroll_var.set(False)
        self.auto_scroll = False    
        
    def _configure_tags(self):
        """Konfiguruje tagi do kolorowania"""
        self.output_text.tag_configure('rx', foreground='#6a9955')  # Odebrane - zielony
        self.output_text.tag_configure('tx', foreground='#ce9178')  # Wysłane - pomarańczowy
        self.output_text.tag_configure('error', foreground='#f48771', background='#3a1b1b')  # Błędy
        self.output_text.tag_configure('timestamp', foreground='#8aa0b8')  # Znaczniki czasu
        self.output_text.tag_configure('info', foreground='#4ec9b0')  # Informacje - turkus
        self.output_text.tag_configure('highlight', background='#555500', foreground='#ffff00')  # Podświetlenie
        self.output_text.tag_configure('bookmark', background='#1e3a5e')  # Zakładka
        self.output_text.tag_configure('ascii', foreground='#b5cea8')  # ASCII table
        
    def _create_tool_button(self, parent, text, command, bg=None, width=None):
        """Tworzy przycisk w stylu toolbara"""
        if bg is None:
            bg = self.theme['bg2']
        btn = tk.Button(parent, text=text, command=command,
                       bg=bg, fg=self.theme['fg'], relief='flat',
                       activebackground=self.theme['bg3'],
                       activeforeground=self.theme['fg'],
                       cursor='hand2')
        if width:
            btn.config(width=width)
        return btn
        
    def _build_stats_panel(self):
        """Buduje panel statystyk (prawy panel)"""
        # Wykorzystanie RAM/CPU
        tk.Label(self.stats_frame, text="📊 STATYSTYKI", bg=self.theme['bg2'], 
                fg=self.theme['fg'], font=('Segoe UI', 9, 'bold')).pack(pady=5)
        
        stats = [
            ("Odebrano:", "0 B", "rx_stat"),
            ("Wysłano:", "0 B", "tx_stat"),
            ("Linie:", "0", "lines_stat"),
            ("Przepływ:", "0 B/s", "speed_stat"),
            ("Czas:", "00:00", "time_stat"),
        ]
        
        for label, value, attr in stats:
            frame = tk.Frame(self.stats_frame, bg=self.theme['bg2'])
            frame.pack(fill='x', padx=5, pady=2)
            tk.Label(frame, text=label, bg=self.theme['bg2'], fg=self.theme['fg2'],
                    width=10, anchor='w').pack(side='left')
            lbl = tk.Label(frame, text=value, bg=self.theme['bg2'], fg=self.theme['fg'],
                          anchor='e')
            lbl.pack(side='right', expand=True)
            setattr(self, attr, lbl)
        
        # Separator
        ttk.Separator(self.stats_frame, orient='horizontal').pack(fill='x', pady=5)
        
        # Przyciski
        tk.Button(self.stats_frame, text="📈 Pokaż wykres", command=self._show_graph,
                 bg=self.theme['accent'], fg='white', relief='flat').pack(fill='x', padx=5, pady=2)
        tk.Button(self.stats_frame, text="🔄 Resetuj", command=self._reset_stats,
                 bg=self.theme['bg3'], fg=self.theme['fg'], relief='flat').pack(fill='x', padx=5, pady=2)
        
    def _build_macros_tab(self, parent):
        """Buduje zakładkę z makrami"""
        # Lista makr
        list_frame = tk.Frame(parent, bg=self.theme['bg'])
        list_frame.pack(side='left', fill='both', expand=True, padx=5, pady=5)
        
        tk.Label(list_frame, text="📋 Zapisz makra", bg=self.theme['bg'], 
                fg=self.theme['fg'], font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        
        # Treeview z makrami
        columns = ('Nazwa', 'Treść', 'Skrót')
        self.macros_tree = ttk.Treeview(list_frame, columns=columns, show='headings', height=15)
        self.macros_tree.heading('Nazwa', text='Nazwa')
        self.macros_tree.heading('Treść', text='Treść')
        self.macros_tree.heading('Skrót', text='Skrót')
        self.macros_tree.column('Nazwa', width=150)
        self.macros_tree.column('Treść', width=300)
        self.macros_tree.column('Skrót', width=100)
        self.macros_tree.pack(fill='both', expand=True)
        
        # Przyciski
        btn_frame = tk.Frame(list_frame, bg=self.theme['bg'])
        btn_frame.pack(fill='x', pady=5)
        
        tk.Button(btn_frame, text="➕ Dodaj makro", command=self._add_macro,
                 bg=self.theme['accent'], fg='white', relief='flat').pack(side='left', padx=2)
        tk.Button(btn_frame, text="✏️ Edytuj", command=self._edit_macro,
                 bg=self.theme['bg2'], fg=self.theme['fg'], relief='flat').pack(side='left', padx=2)
        tk.Button(btn_frame, text="❌ Usuń", command=self._delete_macro,
                 bg=self.theme['error_bg'], fg=self.theme['fg'], relief='flat').pack(side='left', padx=2)
        
        # Panel po prawej - podgląd
        preview_frame = tk.Frame(parent, bg=self.theme['bg2'], width=300)
        preview_frame.pack(side='right', fill='both', expand=False, padx=5, pady=5)
        preview_frame.pack_propagate(False)
        
        tk.Label(preview_frame, text="🔍 Podgląd", bg=self.theme['bg2'],
                fg=self.theme['fg'], font=('Segoe UI', 10, 'bold')).pack(pady=5)
        
        self.macro_preview = ScrolledText(preview_frame, height=10, bg=self.theme['edit_bg'],
                                          fg=self.theme['fg'], wrap='word')
        self.macro_preview.pack(fill='both', expand=True, padx=5, pady=5)
        
    def _build_stats_tab(self, parent):
        """Buduje zakładkę ze statystykami"""
        # Wykresy ASCII
        canvas_frame = tk.Frame(parent, bg=self.theme['bg'])
        canvas_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        # Tu można dodać matplotlib, ale na razie proste statystyki
        stats_text = ScrolledText(canvas_frame, bg=self.theme['edit_bg'],
                                  fg=self.theme['fg'], font=('Consolas', 10))
        stats_text.pack(fill='both', expand=True)
        
        stats_text.insert('end', "STATYSTYKI TRANSMISJI:\n\n")
        stats_text.insert('end', "Odebrane dane: 0 bajtów\n")
        stats_text.insert('end', "Wysłane dane: 0 bajtów\n")
        stats_text.insert('end', "Średnia prędkość: 0 B/s\n")
        stats_text.insert('end', "Liczba linii: 0\n")
        stats_text.insert('end', "Czas połączenia: 0s\n\n")
        
        stats_text.insert('end', "HISTOGRAM DANYCH (ostatnie 100 linii):\n")
        stats_text.insert('end', "[brak danych]\n")
        
        stats_text.config(state='disabled')
        self.stats_text = stats_text
        
    def _build_bookmarks_tab(self, parent):
        """Buduje zakładkę z zakładkami"""
        list_frame = tk.Frame(parent, bg=self.theme['bg'])
        list_frame.pack(fill='both', expand=True, padx=5, pady=5)
        
        tk.Label(list_frame, text="🔖 Zakładki w danych", bg=self.theme['bg'],
                fg=self.theme['fg'], font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        
        self.bookmarks_list = tk.Listbox(list_frame, bg=self.theme['bg2'], fg=self.theme['fg'],
                                         selectbackground=self.theme['accent'])
        self.bookmarks_list.pack(fill='both', expand=True, pady=5)
        
        btn_frame = tk.Frame(list_frame, bg=self.theme['bg'])
        btn_frame.pack(fill='x')
        
        tk.Button(btn_frame, text="➕ Dodaj zakładkę", command=self._add_bookmark,
                 bg=self.theme['accent'], fg='white', relief='flat').pack(side='left', padx=2)
        tk.Button(btn_frame, text="🔍 Idź do", command=self._goto_bookmark,
                 bg=self.theme['bg2'], fg=self.theme['fg'], relief='flat').pack(side='left', padx=2)
        tk.Button(btn_frame, text="❌ Usuń", command=self._delete_bookmark,
                 bg=self.theme['error_bg'], fg=self.theme['fg'], relief='flat').pack(side='left', padx=2)
        
    def _build_settings_tab(self, parent):
        """Buduje zakładkę z ustawieniami"""
        settings_frame = tk.Frame(parent, bg=self.theme['bg'])
        settings_frame.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Grupy ustawień
        groups = [
            ("WYŚWIETLANIE", [
                ("Maksymalna liczba linii w buforze", "buffer_size", "5000"),
                ("Zawijanie wierszy", "word_wrap", True),
                ("Pokazuj numery linii", "show_line_numbers", True),
                ("Auto-zapis do pliku", "auto_log", False),
                ("Katalog na logi", "log_dir", "~/serial_logs"),
                ("Pokazuj znaki niedrukowalne", "show_nonprintable", True),
            ]),
            ("WYSYŁANIE", [
                ("Historia komend", "history_size", "100"),
                ("Auto-uzupełnianie", "auto_complete", True),
                ("Potwierdzanie wysłania", "confirm_send", False),
                ("Tryb końca linii", "line_ending", "\\r\\n"),
            ]),
            ("ZAawansowane", [
                ("Timeout odczytu (ms)", "read_timeout", "100"),
                ("Rozmiar bufora (B)", "buffer_bytes", "4096"),
                ("Ignore puste linie", "ignore_empty", True),
                ("Pokazuj znaki niedrukowalne", "show_nonprintable", True),
            ]),
        ]
        
        row = 0
        for group_name, settings_list in groups:
            # Ramka grupy
            group = tk.LabelFrame(settings_frame, text=group_name, bg=self.theme['bg'],
                                  fg=self.theme['fg'], font=('Segoe UI', 9, 'bold'))
            group.grid(row=row, column=0, sticky='ew', padx=5, pady=5)
            row += 1
        
            for i, (label, key, default) in enumerate(settings_list):
                lbl = tk.Label(group, text=label, bg=self.theme['bg'], fg=self.theme['fg'])
                lbl.grid(row=i, column=0, sticky='w', padx=10, pady=2)
            
                if key == "line_ending":  # SPECJALNA OBSŁUGA DLA KOŃCA LINII
                    var = tk.StringVar(value=default)
                    combo = ttk.Combobox(group, textvariable=var, 
                                         values=['\\n', '\\r\\n', '\\r', 'brak'],
                                         width=10, state='readonly')
                    combo.grid(row=i, column=1, sticky='w', padx=10)
                    setattr(self, f"setting_{key}", var)
                
                    # Dodaj etykietę wyjaśniającą
                    tk.Label(group, text="(LF)   (CR+LF)   (CR)   (brak)", 
                            bg=self.theme['bg'], fg=self.theme['fg2'],
                            font=('Segoe UI', 8)).grid(row=i, column=2, sticky='w', padx=5)
                
                elif isinstance(default, bool):
                    var = tk.BooleanVar(value=default)
                    cb = tk.Checkbutton(group, variable=var, bg=self.theme['bg'],
                                       selectcolor=self.theme['bg2'])
                    cb.grid(row=i, column=1, sticky='w', padx=10)
                    setattr(self, f"setting_{key}", var)
                else:
                    var = tk.StringVar(value=default)
                    entry = tk.Entry(group, textvariable=var, width=10,
                                    bg=self.theme['edit_bg'], fg=self.theme['fg'])
                    entry.grid(row=i, column=1, sticky='w', padx=10)
                    setattr(self, f"setting_{key}", var)
    
        # Przycisk zapisu
        tk.Button(settings_frame, text="💾 Zapisz ustawienia", command=self._save_all_settings,
                 bg=self.theme['accent'], fg='white', relief='flat',
                 padx=20, pady=5).grid(row=row, column=0, pady=10)
        
    def _toggle_advanced(self):
        """Pokazuje/ukrywa panel zaawansowany"""
        if self.advanced_frame.winfo_ismapped():
            self.advanced_frame.pack_forget()
            self.adv_btn.config(text="⚙️")
        else:
            self.advanced_frame.pack(fill='x', padx=5, pady=2, before=self.main_notebook)
            self.adv_btn.config(text="⚙️ ▼")
            
    def _toggle_stats(self):
        """Pokazuje/ukrywa panel statystyk"""
        if self.stats_frame.winfo_ismapped():
            self.stats_frame.pack_forget()
        else:
            self.stats_frame.pack(side='right', fill='y', padx=(5,0))
            
    def _toggle_auto_scroll(self):
        """Przełącza auto-scroll"""
        print(f"Toggle auto-scroll: {self.auto_scroll_var.get()}")
        self.auto_scroll = self.auto_scroll_var.get()
        if self.auto_scroll:
            try:
                self.output_text.see('end')
                print("Przewijanie włączone")
            except Exception as e:
                print(f"Błąd przewijania: {e}")
        else:
            print("Przewijanie wyłączone")

    def _scroll_to_bottom(self):
        """Ręczne przewinięcie na dół"""
        try:
            self.output_text.see('end')
            self.auto_scroll_var.set(True)
            self.auto_scroll = True
        except Exception:
            swallow('serial_monitor')
            
    def _scan_ports(self, show_diagnostics=False):
        """Skanuje porty COM i diagnozuje znane USB-UART bez sterownika."""
        if not HAS_PYSERIAL:
            self.status_bar.config(text="⚠️ Brak pyserial - pip install pyserial")
            return
            
        try:
            ports = list(serial.tools.list_ports.comports())
            port_list = []
            
            for port in ports:
                desc = port.description
                manufacturer = f" [{port.manufacturer}]" if port.manufacturer else ""
                hwid = port.hwid if hasattr(port, 'hwid') else ""
                
                # Dodaj VID/PID jeśli dostępne
                if hasattr(port, 'vid') and port.vid:
                    vidpid = f" ({port.vid:04x}:{port.pid:04x})"
                else:
                    vidpid = ""
                    
                display = f"{port.device} - {desc}{manufacturer}{vidpid}"
                port_list.append(display)
            
            self.port_combo['values'] = port_list
            
            # Zapamiętaj ostatnio używany port
            last_port = self.settings.get('last_serial_port', '')
            if last_port:
                for i, p in enumerate(port_list):
                    if last_port in p:
                        self.port_combo.current(i)
                        break
            elif port_list:
                self.port_combo.current(0)
                
            # FIX23: pyserial nie pokaże urządzenia z brakującym sterownikiem.
            # Dodatkowo pytamy Windows PnP (read-only, bez uprawnień admina).
            issues = scan_windows_usb_serial_issues()
            self._last_port_diagnostics = issues

            if issues:
                diagnostic = format_port_issue(issues[0])
                self.status_bar.config(text=f"⚠️ {diagnostic}")
                logger.warning("Diagnostyka portu: %s", diagnostic)
                if show_diagnostics:
                    messagebox.showwarning(
                        "Urządzenie USB bez działającego portu COM",
                        diagnostic +
                        "\n\nStudioINOcompare wykryło urządzenie w Windows, ale nie może utworzyć "
                        "portu COM bez poprawnego sterownika systemowego."
                    )
            else:
                self.status_bar.config(text=f"Znaleziono {len(ports)} portów")
                if show_diagnostics and not ports:
                    messagebox.showinfo(
                        "Skan portów COM",
                        "Nie znaleziono portów COM ani znanego urządzenia USB-UART z błędem sterownika."
                    )
                
        except Exception as e:
            logger.error(f"Błąd skanowania portów: {e}")
            self.status_bar.config(text=f"❌ Błąd skanowania: {e}")
            
    def _connect(self):
        """Łączy z portem z ZAJEBISTYMI opcjami"""
        if not HAS_PYSERIAL:
            messagebox.showerror("Błąd", "Moduł pyserial nie jest zainstalowany.\nUruchom: pip install pyserial")
            return
            
        port_text = self.port_var.get()
        if not port_text:
            messagebox.showwarning("Uwaga", "Wybierz port")
            return
            
        port = port_text.split(' - ')[0] if ' - ' in port_text else port_text
        
        try:
            # Pobierz wszystkie parametry
            baudrate = int(self.baud_var.get())
            bytesize = int(self.databits_var.get())
            stopbits = float(self.stopbits_var.get())
            timeout = float(self.timeout_var.get())
            
            # Parzystość
            parity_map = {'Brak': 'N', 'Parzysty': 'E', 'Nieparzysty': 'O', 'Mark': 'M', 'Space': 'S'}
            parity = parity_map.get(self.parity_var.get(), 'N')
            
            # Otwórz port z zaawansowanymi opcjami
            self.serial_port = serial.Serial(
                port=port,
                baudrate=baudrate,
                bytesize=bytesize,
                parity=parity,
                stopbits=stopbits,
                timeout=timeout,
                write_timeout=timeout,
                dsrdtr=self.dtr_var.get(),
                rtscts=self.rts_var.get(),
                exclusive=True  # blokada portu
            )
            
            self.is_connected = True
            self.reader_running = True
            self.start_time = time.time()
            self.bytes_received = 0
            self.bytes_sent = 0
            self.line_count = 0
            
            self.connect_btn.config(text="🔌 Rozłącz", bg='#d45a5a')
            self.status_bar.config(text=f"✅ Połączono: {port} @ {baudrate} baud | DTR={self.dtr_var.get()} RTS={self.rts_var.get()}")
            
            # Zapisz ustawienia
            self.settings.set('last_serial_port', port)
            self._save_settings()
            
            # Uruchom wątek odczytu
            self.reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self.reader_thread.start()
            
            self._append_output(f"\n🚀 Połączono z {port} @ {baudrate} baud\n", 'info')
            self._append_output(f"📊 Parametry: {bytesize}{parity}{stopbits} | Timeout: {timeout}s\n", 'info')
            self._append_output("-" * 50 + "\n", 'info')
            
        except Exception as e:
            messagebox.showerror("Błąd połączenia", f"Nie można otworzyć portu:\n{e}")
            logger.error(f"Błąd połączenia: {e}")
            self.status_bar.config(text=f"❌ Błąd: {e}")
            
    def _reader_loop(self):
        """Główna pętla odczytu z portu - z lepszą obsługą końca linii"""
        buffer = b''
        last_update = time.time()
        last_rx = time.time()
        bytes_last_sec = 0
        PARTIAL_FLUSH_S = 0.15  # FIX36: tekst bez \n (np. „> ”) pokazujemy po 150 ms ciszy
    
        while self.reader_running and self.serial_port and self.serial_port.is_open:
            try:
                if self.serial_port.in_waiting:
                    data = self.serial_port.read(self.serial_port.in_waiting)
                    if data:
                        last_rx = time.time()
                        buffer += data
                        self.bytes_received += len(data)
                        bytes_last_sec += len(data)
                    
                        # Aktualizacja statystyk co sekundę
                        now = time.time()
                        if now - last_update >= 1.0:
                            self.after(0, self._update_stats, bytes_last_sec)
                            bytes_last_sec = 0
                            last_update = now
                    
                        # Przetwarzaj dane - szukaj znaków końca linii
                        while True:
                            # Szukaj \n (LF) lub \r (CR)
                            lf_pos = buffer.find(b'\n')
                            cr_pos = buffer.find(b'\r')
                        
                            if lf_pos >= 0 or cr_pos >= 0:
                                # Znaleziono koniec linii - weź najwcześniejszy
                                if lf_pos >= 0 and (cr_pos < 0 or lf_pos < cr_pos):
                                    pos = lf_pos
                                    line = buffer[:pos]  # bez \n
                                    buffer = buffer[pos+1:]  # usuń do \n włącznie
                                
                                    # Sprawdź czy to \r\n (CR+LF)
                                    if line.endswith(b'\r'):
                                        line = line[:-1]  # usuń \r
                                
                                    if line or not getattr(self, 'setting_ignore_empty', True):
                                        self.line_count += 1
                                        if not self.pause_display:
                                            self._rx_put(line, True)
                                else:
                                    # Mamy \r (CR) - to może być sam CR lub część \r\n
                                    if cr_pos + 1 < len(buffer) and buffer[cr_pos + 1] == ord('\n'):
                                        # To jest \r\n - przesuń o 2
                                        line = buffer[:cr_pos]  # bez \r
                                        buffer = buffer[cr_pos+2:]  # usuń \r\n
                                        if line or not getattr(self, 'setting_ignore_empty', True):
                                            self.line_count += 1
                                            if not self.pause_display:
                                                self._rx_put(line, True)
                                    else:
                                        # Samo \r - traktuj jako koniec linii
                                        line = buffer[:cr_pos]  # bez \r
                                        buffer = buffer[cr_pos+1:]  # usuń \r
                                        if line or not getattr(self, 'setting_ignore_empty', True):
                                            self.line_count += 1
                                            if not self.pause_display:
                                                self._rx_put(line, True)
                            else:
                                # Brak znaków końca linii - czekaj na więcej danych
                                break
                    else:
                        time.sleep(0.005)
                else:
                    if buffer and (time.time() - last_rx) >= PARTIAL_FLUSH_S:
                        if not self.pause_display:
                            self._rx_put(buffer, False)
                        buffer = b''
                    time.sleep(0.005)
                
            except Exception as e:
                if self.reader_running:
                    self.after(0, self._append_output, f"❌ Błąd odczytu: {e}\n", 'error')
                break
            
        # Wyślij resztę bufora przy zamykaniu
        if buffer and not self.pause_display:
            self.line_count += 1
            self._rx_put(buffer, False)
            
    # ------------------------------------------------------------------
    # FIX34: kolejka odbioru. Wcześniej każda linia szła przez
    # self.after(0, fn, line, has_lf=True) – after() nie przyjmuje argumentów
    # nazwanych, więc pierwsza odebrana linia kończyła odczyt błędem TypeError.
    # Teraz wątek wkłada linie do kolejki, a GUI odbiera je paczkami co 30 ms.
    # ------------------------------------------------------------------
    RX_PUMP_MS = 30
    RX_MAX_LINES_PER_TICK = 400

    def _rx_put(self, data: bytes, has_lf: bool) -> None:
        q = getattr(self, "_rx_queue", None)
        if q is None:
            q = self._rx_queue = queue.Queue()
        q.put((data, has_lf))
        if not getattr(self, "_rx_pump_scheduled", False):
            self._rx_pump_scheduled = True
            try:
                self.after(0, self._rx_pump)
            except Exception:
                self._rx_pump_scheduled = False

    def _rx_pump(self) -> None:
        q = getattr(self, "_rx_queue", None)
        processed = 0
        try:
            while q is not None and processed < self.RX_MAX_LINES_PER_TICK:
                data, has_lf = q.get_nowait()
                self._process_received_line(data, has_lf=has_lf)
                processed += 1
        except queue.Empty:
            pass
        except Exception as e:
            logger.error(f"_rx_pump: {e}")
        # Najpierw zdejmujemy flagę, potem sprawdzamy kolejkę – wątek robi
        # odwrotnie (put, potem sprawdza flagę), więc żadna linia nie utknie.
        self._rx_pump_scheduled = False
        if q is not None and not q.empty():
            self._rx_pump_scheduled = True
            self.after(self.RX_PUMP_MS, self._rx_pump)

    def _process_received_line(self, data: bytes, has_lf: bool = True):
        """Przetwarza pojedynczą linię danych z informacją czy ma znak nowej linii"""
        try:
            # Hex mode
            if self.hex_var.get():
                hex_str = ' '.join(f'{b:02X}' for b in data)
                display = hex_str
                if has_lf:
                    display += '\n'
            else:
                # Próbuj różne kodowania
                try:
                    display = data.decode('utf-8')
                except UnicodeDecodeError:
                    try:
                        display = data.decode('latin-1')
                    except Exception:
                        display = str(data)
            
                # Konwersja znaków niedrukowalnych (opcjonalnie)
                if getattr(self, 'setting_show_nonprintable', True):
                    # Zamień znaki specjalne na reprezentację
                    display = (display.replace('\r', '\\r')
                                     .replace('\n', '\\n')
                                     .replace('\t', '\\t')
                                     .replace('\b', '\\b')
                                     .replace('\f', '\\f'))
            
                # Dodaj znak nowej linii jeśli był w danych
                if has_lf:
                    display += '\n'
        
            # Zastosuj filtr
            filter_text = self.filter_entry.get()
            if filter_text and filter_text not in display:
                return
            
            # Dodaj znacznik czasu (FIX36: tylko na początku linii, nie przy jej dokończeniu)
            if self.timestamp_var.get() and not getattr(self, "_rx_line_open", False):
                timestamp = datetime.now().strftime('%H:%M:%S.%f')[:-3]
                self._append_output(f"[{timestamp}] ", 'timestamp')
            
            self._append_output(display, 'rx')
            self._rx_line_open = not has_lf
        
            # Zastosuj podświetlenie
            highlight = self.highlight_entry.get()
            if highlight and highlight in display:
                self._highlight_text(highlight)
            
            # Auto-zapis do pliku
            if self.log_to_file and self.log_file:
                try:
                    self.log_file.write(display)
                    self.log_file.flush()
                except Exception:
                    swallow('serial_monitor')
                
        except Exception as e:
            self._append_output(f"<błąd: {e}>\n", 'error')
            
    def _send_data(self, with_newline=False):
        """Wysyła dane z uwzględnieniem ustawień końca linii"""
        if not self.is_connected or not self.serial_port:
            messagebox.showwarning("Uwaga", "Najpierw połącz się z portem")
            return
        
        data = self.send_entry.get()
    
        # Dodaj znak nowej linii zgodnie z ustawieniami
        if with_newline:
            line_ending = self.line_ending
            if line_ending == '\\n':
                data += '\n'
            elif line_ending == '\\r\\n':
                data += '\r\n'
            elif line_ending == '\\r':
                data += '\r'
            # 'brak' - nic nie dodawaj
    
        if not data and not with_newline:
            return
        
        # Dodaj do historii
        if data not in self.command_history:
            self.command_history.append(data)
            if len(self.command_history) > 100:
                self.command_history.pop(0)
        self.history_pos = -1
        
        try:
            # Obsługa znaków specjalnych
            data = (data.replace('\\n', '\n')
                       .replace('\\r', '\r')
                       .replace('\\t', '\t')
                       .replace('\\b', '\b')
                       .replace('\\f', '\f')
                       .replace('\\\\', '\\'))
            
            # Hex mode - wyślij jako bajty
            if self.hex_var.get() and all(c in '0123456789ABCDEFabcdef ' for c in data):
                hex_str = data.replace(' ', '')
                if len(hex_str) % 2 == 0:
                    bytes_to_send = bytes.fromhex(hex_str)
                else:
                    self._append_output("❌ Nieparzysta liczba znaków HEX\n", 'error')
                    return
            else:
                bytes_to_send = data.encode('utf-8')
            
            # Wyślij
            self.serial_port.write(bytes_to_send)
            self.bytes_sent += len(bytes_to_send)
            
            # Wyświetl w monitorze
            if self.timestamp_var.get():
                timestamp = datetime.now().strftime('%H:%M:%S.%f')[:-3]
                self._append_output(f"[{timestamp}] → ", 'timestamp')
            else:
                self._append_output("→ ", 'timestamp')
                
            display_data = data.replace('\n', '\\n').replace('\r', '\\r')
            self._append_output(f"{display_data}\n", 'tx')
            
            # Wyczyść pole
            self.send_entry.delete(0, 'end')
            
        except Exception as e:
            self._append_output(f"❌ Błąd wysyłania: {e}\n", 'error')
            
    def _append_output(self, text: str, tag: str = None):
        """Dodaje tekst zoptymalizowany dla dużych ilości danych"""
        try:
            self.output_text.config(state='normal')
        
            # Dodaj numer linii
            if self.show_line_numbers:
                line_count = int(self.output_text.index('end-1c').split('.')[0])
                self._update_line_numbers(line_count)
        
            # Wstaw tekst
            if tag:
                self.output_text.insert('end', text, tag)
            else:
                self.output_text.insert('end', text)
        
            # Ogranicz bufor - POPRAWIONE: używamy .get() na StringVar
            lines = int(self.output_text.index('end-1c').split('.')[0])
        
            # Sprawdź czy setting_buffer_size istnieje i jest StringVar
            if hasattr(self, 'setting_buffer_size'):
                try:
                    max_lines = int(self.setting_buffer_size.get())  # ← .get() jest kluczowe!
                except Exception:
                    max_lines = 5000
            else:
                max_lines = 5000
            
            if lines > max_lines:
                self.output_text.delete('1.0', f'{lines - max_lines}.0')
        
             # AUTO-SCROLL
            if hasattr(self, 'auto_scroll_var') and self.auto_scroll_var.get():
                self.output_text.see('end')
                self.output_text.update_idletasks()
        
            self.output_text.config(state='normal')
        
        except Exception as e:
            print(f"Błąd w _append_output: {e}")
            logger.error(f"Błąd wyświetlania: {e}")
            
    def _update_line_numbers(self, line_count):
        """Aktualizuje numery linii"""
        try:
            self.line_numbers.config(state='normal')
            self.line_numbers.delete('1.0', 'end')
            
            # Pokaż numery od 1 do line_count
            numbers = '\n'.join(str(i) for i in range(1, line_count + 1))
            self.line_numbers.insert('1.0', numbers)
            
            self.line_numbers.config(state='disabled')
        except Exception:
            swallow('serial_monitor')
            
    def _highlight_text(self, text):
        """Podświetla tekst"""
        try:
            self.output_text.tag_remove('highlight', '1.0', 'end')
            start = '1.0'
            while True:
                pos = self.output_text.search(text, start, 'end')
                if not pos:
                    break
                end = f"{pos}+{len(text)}c"
                self.output_text.tag_add('highlight', pos, end)
                start = end
        except Exception:
            swallow('serial_monitor')
            
    def _apply_filter(self, event=None):
        """Aplikuje filtr na wyświetlane dane"""
        # To wymagałoby ponownego wyświetlenia bufora
        # Na razie tylko informacja
        filter_text = self.filter_entry.get()
        if filter_text:
            self.status_bar.config(text=f"🔍 Filtr: {filter_text}")
        else:
            self._update_stats()
            
    def _apply_highlight(self, event=None):
        """Aplikuje podświetlenie"""
        text = self.highlight_entry.get()
        if text:
            self._highlight_text(text)
            
    def _update_stats(self, bytes_per_sec=0):
        """Aktualizuje statystyki"""
        if self.is_connected and self.start_time:
            elapsed = time.time() - self.start_time
            
            # Formatuj rozmiary
            def format_size(size):
                for unit in ['B', 'KB', 'MB']:
                    if size < 1024:
                        return f"{size:.1f} {unit}"
                    size /= 1024
                return f"{size:.1f} GB"
            
            # Aktualizuj etykiety
            if hasattr(self, 'rx_stat'):
                self.rx_stat.config(text=format_size(self.bytes_received))
            if hasattr(self, 'tx_stat'):
                self.tx_stat.config(text=format_size(self.bytes_sent))
            if hasattr(self, 'lines_stat'):
                self.lines_stat.config(text=str(self.line_count))
            if hasattr(self, 'speed_stat'):
                self.speed_stat.config(text=f"{format_size(bytes_per_sec)}/s")
            if hasattr(self, 'time_stat'):
                mins, secs = divmod(int(elapsed), 60)
                hours, mins = divmod(mins, 60)
                self.time_stat.config(text=f"{hours:02d}:{mins:02d}:{secs:02d}")
                
            # Aktualizuj tekst statystyk
            if hasattr(self, 'stats_text'):
                try:
                    self.stats_text.config(state='normal')
                    self.stats_text.delete('1.0', 'end')
                    self.stats_text.insert('end', "STATYSTYKI TRANSMISJI:\n\n")
                    self.stats_text.insert('end', f"Odebrane dane: {format_size(self.bytes_received)}\n")
                    self.stats_text.insert('end', f"Wysłane dane: {format_size(self.bytes_sent)}\n")
                    self.stats_text.insert('end', f"Średnia prędkość: {format_size(self.bytes_received/elapsed if elapsed>0 else 0)}/s\n")
                    self.stats_text.insert('end', f"Liczba linii: {self.line_count}\n")
                    self.stats_text.insert('end', f"Czas połączenia: {int(elapsed)}s\n")
                    self.stats_text.config(state='disabled')
                except Exception:
                    swallow('serial_monitor')
                    
    def _reset_stats(self):
        """Resetuje statystyki"""
        self.bytes_received = 0
        self.bytes_sent = 0
        self.line_count = 0
        self.start_time = time.time()
        self._update_stats()
        
    def _add_bookmark(self):
        """Dodaje zakładkę w bieżącej pozycji"""
        try:
            pos = self.output_text.index('insert')
            line = pos.split('.')[0]
            text = self.output_text.get(f"{line}.0", f"{line}.end").strip()
            if text:
                self.bookmarks.append((pos, text))
                self.bookmarks_list.insert('end', f"Linia {line}: {text[:50]}")
                self.output_text.tag_add('bookmark', f"{line}.0", f"{line}.end")
        except Exception:
            swallow('serial_monitor')
            
    def _goto_bookmark(self):
        """Idzie do wybranej zakładki"""
        sel = self.bookmarks_list.curselection()
        if sel and sel[0] < len(self.bookmarks):
            pos, _ = self.bookmarks[sel[0]]
            self.output_text.see(pos)
            self.output_text.tag_add('sel', pos, f"{pos}+1l")
            
    def _delete_bookmark(self):
        """Usuwa zakładkę"""
        sel = self.bookmarks_list.curselection()
        if sel:
            idx = sel[0]
            pos, _ = self.bookmarks[idx]
            self.output_text.tag_remove('bookmark', pos, f"{pos}+1l")
            del self.bookmarks[idx]
            self.bookmarks_list.delete(idx)
            
    def _add_macro(self):
        """Dodaje nowe makro"""
        # Prosty dialog
        name = simpledialog.askstring("Nowe makro", "Nazwa makra:", parent=self)
        if not name:
            return
        
        content = simpledialog.askstring("Nowe makro", "Treść makra:", parent=self)
        if content is None:  # anulowano
            return
        
        shortcut = simpledialog.askstring("Nowe makro", "Skrót klawiszowy (np. F2):", parent=self)
    
        self.macros[name] = {
            'content': content if content else '',
            'shortcut': shortcut if shortcut else ''
        }
        self._save_macros()
        self._refresh_macros_list()
        self.status_bar.config(text=f"✅ Dodano makro: {name}")
        
    def _edit_macro(self):
        """Edytuje istniejące makro"""
        selected = self.macros_tree.selection()
        if not selected:
            messagebox.showwarning("Uwaga", "Wybierz makro do edycji")
            return
    
        # Pobierz nazwę makra
        item = self.macros_tree.item(selected[0])
        name = item['values'][0]
    
        if name not in self.macros:
            return
    
        # Edytuj nazwę
        new_name = simpledialog.askstring("Edytuj makro", "Nazwa makra:", 
                                      initialvalue=name, parent=self)
        if not new_name:
            return
    
        # Edytuj treść
        current_content = self.macros[name]['content']
        new_content = simpledialog.askstring("Edytuj makro", "Treść makra:",
                                        initialvalue=current_content, parent=self)
        if new_content is None:  # anulowano
            return
    
        # Edytuj skrót
        current_shortcut = self.macros[name].get('shortcut', '')
        new_shortcut = simpledialog.askstring("Edytuj makro", "Skrót klawiszowy (np. F2):",
                                         initialvalue=current_shortcut, parent=self)
    
        # Jeśli zmieniono nazwę, usuń stare i dodaj nowe
        if new_name != name:
            del self.macros[name]
    
        self.macros[new_name] = {
            'content': new_content,
            'shortcut': new_shortcut if new_shortcut else ''
        }
    
        self._save_macros()
        self._refresh_macros_list()
        self.status_bar.config(text=f"✅ Makro '{new_name}' zaktualizowane")

    def _delete_macro(self):
        """Usuwa makro"""
        selected = self.macros_tree.selection()
        if not selected:
            messagebox.showwarning("Uwaga", "Wybierz makro do usunięcia")
            return
    
        item = self.macros_tree.item(selected[0])
        name = item['values'][0]
    
        if messagebox.askyesno("Potwierdzenie", f"Usunąć makro '{name}'?"):
            if name in self.macros:
                del self.macros[name]
                self._save_macros()
                self._refresh_macros_list()
                self.status_bar.config(text=f"✅ Makro '{name}' usunięte")    
        
    def _refresh_macros_list(self):
        """Odświeża listę makr"""
        for item in self.macros_tree.get_children():
            self.macros_tree.delete(item)
            
        for name, data in self.macros.items():
            self.macros_tree.insert('', 'end', values=(name, data['content'][:50], data.get('shortcut', '')))
            
    def _save_macros(self):
        """Zapisuje makra do pliku"""
        try:
            macros_file = Config.APP_DIR / 'macros.json'
            with open(macros_file, 'w', encoding='utf-8') as f:
                json.dump(self.macros, f, indent=2)
        except Exception as e:
            logger.error(f"Błąd zapisu makr: {e}")
            
    def _load_macros(self):
        """Ładuje makra z pliku"""
        try:
            macros_file = Config.APP_DIR / 'macros.json'
            if macros_file.exists():
                with open(macros_file, 'r', encoding='utf-8') as f:
                    self.macros = json.load(f)
            else:
                # Domyślne makra
                self.macros = {
                    'AT': {'content': 'AT\r\n', 'shortcut': 'F2'},
                    'AT+RST': {'content': 'AT+RST\r\n', 'shortcut': 'F3'},
                    'AT+CWMODE?': {'content': 'AT+CWMODE?\r\n', 'shortcut': 'F4'},
                }
            self._refresh_macros_list()
        except Exception as e:
            logger.error(f"Błąd ładowania makr: {e}")
            self.macros = {}
            
    def _show_macros_menu(self):
        """Pokazuje menu makr"""
        menu = tk.Menu(self, tearoff=0, bg=self.theme['bg2'], fg=self.theme['fg'])
        for name, data in self.macros.items():
            menu.add_command(label=f"{name}: {data['content'][:20]}", 
                           command=lambda c=data['content']: self._send_macro(c))
        menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        
    def _send_macro(self, content):
        """Wysyła makro"""
        self.send_entry.delete(0, 'end')
        self.send_entry.insert(0, content)
        self._send_data()
        
    def _save_log(self):
        """Zapisuje log do pliku"""
        try:
            filename = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("Pliki tekstowe", "*.txt"), ("Wszystkie pliki", "*.*")],
                initialfile=f"serial_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            )
            if filename:
                content = self.output_text.get('1.0', 'end-1c')
                with open(filename, 'w', encoding='utf-8') as f:
                    f.write(content)
                self.status_bar.config(text=f"✅ Log zapisany: {os.path.basename(filename)}")
        except Exception as e:
            messagebox.showerror("Błąd", f"Nie można zapisać logu:\n{e}")
            
    def _show_graph(self):
        """Pokazuje wykres (placeholder)"""
        messagebox.showinfo("Wykres", "Funkcja w budowie - będzie wykres przepływności w czasie rzeczywistym!")
        
    def _history_up(self, event):
        """Przegląda historię w górę"""
        if not self.command_history:
            return
        if self.history_pos == -1:
            self.history_pos = len(self.command_history) - 1
        else:
            self.history_pos = max(0, self.history_pos - 1)
        self.send_entry.delete(0, 'end')
        self.send_entry.insert(0, self.command_history[self.history_pos])
        
    def _history_down(self, event):
        """Przegląda historię w dół"""
        if not self.command_history or self.history_pos == -1:
            return
        self.history_pos = min(len(self.command_history) - 1, self.history_pos + 1)
        self.send_entry.delete(0, 'end')
        if self.history_pos < len(self.command_history):
            self.send_entry.insert(0, self.command_history[self.history_pos])
        else:
            self.history_pos = -1
            
    def _auto_complete(self, event):
        """Auto-uzupełnianie komend"""
        text = self.send_entry.get()
        if not text:
            return 'break'
            
        # Szukaj w historii
        matches = [cmd for cmd in self.command_history if cmd.startswith(text)]
        if matches:
            self.send_entry.delete(0, 'end')
            self.send_entry.insert(0, matches[0])
            self.send_entry.select_range(len(text), 'end')
        return 'break'
        
    def _toggle_connection(self):
        """Łączy/rozłącza"""
        if not self.is_connected:
            self._connect()
        else:
            self._disconnect()
            
    def _disconnect(self):
        """Rozłącza z portem"""
        self.reader_running = False
        self._rx_line_open = False
        if self.serial_port and self.serial_port.is_open:
            try:
                self.serial_port.close()
            except Exception:
                swallow('serial_monitor')
                
        self.is_connected = False
        self.serial_port = None
        self.connect_btn.config(text="🔌 Połącz", bg=self.theme['accent'])
        self.status_bar.config(text="Rozłączony")
        self._append_output("\n--- Rozłączono ---\n", 'info')
        
        # Zamknij plik logu jeśli był otwarty
        if self.log_file:
            try:
                self.log_file.close()
            except Exception:
                swallow('serial_monitor')
            self.log_file = None
            
    def _clear_display(self):
        """Czyści okno wyjściowe"""
        self.output_text.config(state='normal')
        self.output_text.delete('1.0', 'end')
        self.output_text.config(state='normal')
        self.line_numbers.config(state='normal')
        self.line_numbers.delete('1.0', 'end')
        self.line_numbers.config(state='disabled')
        self.bookmarks.clear()
        self.bookmarks_list.delete(0, 'end')
        self._reset_stats()
        
    def _load_settings(self):
        """Wczytuje zapisane ustawienia"""
        try:
            self.baud_var.set(self.settings.get('serial_baud', '115200'))
            self.databits_var.set(self.settings.get('serial_databits', '8'))
            self.stopbits_var.set(self.settings.get('serial_stopbits', '1'))
            self.parity_var.set(self.settings.get('serial_parity', 'Brak'))
            self.timeout_var.set(self.settings.get('serial_timeout', '0.5'))
            self.dtr_var.set(self.settings.get('serial_dtr', True))
            self.rts_var.set(self.settings.get('serial_rts', True))
            # Ustawienia wyświetlania
            self.line_ending = self.settings.get('serial_line_ending', '\\r\\n')
        
            # Ustawienia z zakładki konfiguracji (jeśli istnieją)
            if hasattr(self, 'setting_buffer_size'):
                self.setting_buffer_size.set(self.settings.get('serial_buffer_size', '5000'))
            if hasattr(self, 'setting_word_wrap'):
                self.setting_word_wrap.set(self.settings.get('serial_word_wrap', True))
            if hasattr(self, 'setting_show_line_numbers'):
                self.setting_show_line_numbers.set(self.settings.get('serial_show_line_numbers', True))
            if hasattr(self, 'setting_auto_log'):
                self.setting_auto_log.set(self.settings.get('serial_auto_log', False))
            if hasattr(self, 'setting_show_nonprintable'):
                self.setting_show_nonprintable.set(self.settings.get('serial_show_nonprintable', True))
            if hasattr(self, 'setting_line_ending'):
                self.setting_line_ending.set(self.settings.get('serial_line_ending', '\\r\\n'))
            
        except Exception as e:
            logger.error(f"Błąd wczytywania ustawień: {e}")
            
    def _save_settings(self):
        """Zapisuje ustawienia podstawowe"""
        try:
            self.settings.set('serial_baud', self.baud_var.get())
            self.settings.set('serial_databits', self.databits_var.get())
            self.settings.set('serial_stopbits', self.stopbits_var.get())
            self.settings.set('serial_parity', self.parity_var.get())
            self.settings.set('serial_timeout', self.timeout_var.get())
            self.settings.set('serial_dtr', self.dtr_var.get())
            self.settings.set('serial_rts', self.rts_var.get())
            self.settings.set('serial_line_ending', self.line_ending)
            self.settings.save()
        except Exception as e:
            logger.error(f"Błąd zapisu ustawień: {e}")
            
    def _save_all_settings(self):
        """Zapisuje wszystkie ustawienia z zakładki konfiguracji"""
        try:
            # Podstawowe
            self._save_settings()
        
            # Zaawansowane ustawienia
            if hasattr(self, 'setting_buffer_size'):
                self.settings.set('serial_buffer_size', self.setting_buffer_size.get())
            if hasattr(self, 'setting_word_wrap'):
                self.settings.set('serial_word_wrap', self.setting_word_wrap.get())
            if hasattr(self, 'setting_show_line_numbers'):
                self.settings.set('serial_show_line_numbers', self.setting_show_line_numbers.get())
            if hasattr(self, 'setting_auto_log'):
                self.settings.set('serial_auto_log', self.setting_auto_log.get())
            if hasattr(self, 'setting_show_nonprintable'):
                self.settings.set('serial_show_nonprintable', self.setting_show_nonprintable.get())
            if hasattr(self, 'setting_line_ending'):
                line_end = self.setting_line_ending.get()
                self.settings.set('serial_line_ending', line_end)
                self.line_ending = line_end  # aktualizuj bieżące ustawienie
        
            self.settings.save()
            messagebox.showinfo("Sukces", "Ustawienia zostały zapisane!")
            self.status_bar.config(text="✅ Ustawienia zapisane")
        
        except Exception as e:
            messagebox.showerror("Błąd", f"Nie można zapisać ustawień:\n{e}")
            logger.error(f"Błąd zapisu ustawień: {e}")
        
    def destroy(self):
        """Zamyka zakładkę"""
        self._disconnect()
        self._save_settings()
        super().destroy()

# ============================================================================
# GŁÓWNA APLIKACJA
# ============================================================================
