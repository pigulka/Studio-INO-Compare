#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.main_window."""

from core.safe import swallow
from ui.panels.ai_build_assistant import AIChatTab
import tkinter as tk
from tkinter import filedialog, messagebox
import os
import sys
import subprocess
import json
import time
from typing import Optional
from pathlib import Path
try:
    import serial  # noqa: F401
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False

from ui.dialogs.find_dialog import FindDialog

from core.config import Config, SettingsManager
from core.logger import logger
from core.version import VERSION, is_frozen
from ui.theme import Theme
from ui.editors.multi_file_editor import MultiFileEditor
from ui.panels.analysis_panel import AnalysisPanel
from ui.panels.build_panel import BuildPanel
from ui.panels.diff_view import DiffView
from ui.panels.project_files import ProjectFilesPanel
from ui.panels.serial_monitor import SerialMonitorTab
from ui.widgets.function_view import FunctionView
from ui.panels.local_ai_panel import LocalAIPanel
from ui.panels.openai_panel import OpenAIPanel
from analyzers.code_analyzer import CodeAnalyzer
from cli.arduino_cli import ArduinoCLIManager
from controllers.build_controller import BuildController
from ui.mixins.logs_mixin import LogsMixin
from ui.mixins.board_mixin import BoardMixin
from ui.mixins.files_mixin import FilesMixin
from ui.mixins.theme_mixin import ThemeMixin
from ui.mixins.layout_mixin import LayoutMixin
from ui.mixins.ai_mixin import AIMixin
from core.file_io import load_code
# FIX33: importy brakujące po podziale monolitu (NameError w runtime)
from analyzers.syntax_validator import SyntaxValidator
from ui.dialogs.network_dialog import NetworkTestDialog

class ArduinoEditor(LogsMixin, BoardMixin, FilesMixin, ThemeMixin, LayoutMixin, AIMixin, tk.Tk):
    def __init__(self):
        super().__init__()

        self.settings = SettingsManager()
        self.build_controller = BuildController(self)
        self.last_build_log_path = None
        self._last_cli_output_text = ""

        self.title("StudioINOcompare")

        self.last_cli_action = ""
        self.last_cli_command = ""
        self.last_cli_output = ""
        self.last_cli_returncode = None

        # FIX35: nowy wygląd – stare motywy (deep_black, dark_blue…) → graphite
        raw_theme = self.settings.get('theme', Theme.DEFAULT)
        if int(self.settings.get('ui_revision', 0) or 0) < 35:
            raw_theme = Theme.resolve(raw_theme)
            self.settings.set('theme', raw_theme)
            self.settings.set('ui_revision', 35)
        self.theme = Theme.get(str(raw_theme))
       
        self._apply_saved_geometry()

        self.configure(bg=self.theme['bg'])
        self._apply_tk_defaults()

        self.current_file: Optional[str] = None
        self.analyzer = CodeAnalyzer()

        self._analysis_pending = False
        self._last_code_hash: Optional[int] = None

        self.project_root = None
        self.main_ino = None
        self.cli = ArduinoCLIManager()

        # FIX34: referencje ustawiane PRZED budową UI – wcześniej były zerowane
        # po _build_ui(), więc aplikacja gubiła zakładkę monitora portu.
        self.serial_monitor_tab = None  # referencja do zakładki monitora
        self.serial_monitor_instance = None  # referencja do instancji monitora

        self._setup_styles()
        self._build_ui()
        self._restore_settings()
        self._check_autosave_recovery()
        self.after(300, self._check_recovery)

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind('<Configure>', self._on_configure)

        logger.info("Aplikacja uruchomiona")
       
    def _check_recovery(self) -> None:
        """Sprawdza czy są autosave i proponuje odzyskanie."""
        try:
            autosave_dir = Config.APP_DIR / "autosave"
            if not autosave_dir.exists():
                return

            files = sorted(autosave_dir.glob("*.autosave"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not files:
                return

            newest = files[0]
            age_sec = time.time() - newest.stat().st_mtime
            if age_sec > 3 * 24 * 3600:
                return

            if not messagebox.askyesno(
                "Recovery",
                f"Wykryto kopie AutoSave ({len(files)}).\n\nOdzyskać niezapisane pliki?"
            ):
                return

            self._open_recovery_window(files)

        except Exception as e:
            logger.debug(f"_check_recovery error: {e}")  

    def _open_recovery_window(self, files: list[Path]) -> None:
        """Otwiera odzyskane pliki jako taby."""
        try:
            if not files:
                return
                
            # Uproszczona wersja - otwórz najnowszy plik
            latest = files[0]
            with open(latest, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            content = data.get('content', '')
            path = data.get('path', '')
            
            tab_id = self.editor.new_tab(path if path else None, content)
            self.editor.switch_to(tab_id)
            self.editor.mark_modified(tab_id, True)
            
            messagebox.showinfo("Odzyskano", f"Odzyskano plik z: {latest.name}")
            
        except Exception as e:
            logger.error(f"Błąd odzyskiwania: {e}")
            messagebox.showerror("Błąd", f"Nie udało się odzyskać plików: {e}")

    # ------------------------------------------------------------
    #  THEME / STYLES
    # ------------------------------------------------------------

    def _apply_saved_geometry(self) -> None:
        """Przywraca rozmiar/pozycję okna z settings.json."""
        try:
            geom = self.settings.get("window_geometry")
            if geom and isinstance(geom, str) and "x" in geom:
                self.geometry(geom)
        except Exception:
            swallow('main_window')

    def set_status(self, text: str) -> None:
        """Komunikat w pasku stanu."""
        try:
            if hasattr(self, 'valid_lbl'):
                self.valid_lbl.config(text=text)
        except Exception:
            swallow('main_window')

    # ------------------------------------------------------------
    #  AUTOSAVE RECOVERY
    # ------------------------------------------------------------

    def _check_autosave_recovery(self) -> None:
        """Odzysk autosave"""
        try:
            if not self.settings.get("autosave_enabled", False):
                logger.info("AutoSave wyłączony w ustawieniach – pomijam recovery")
                return

            autosave_dir = self.settings.autosave_dir()
            if not os.path.isdir(autosave_dir):
                return

            files = [f for f in os.listdir(autosave_dir)
                     if f.lower().startswith("autosave_") and f.lower().endswith(".ino")]
            if not files:
                return

            files.sort()
            last_file = os.path.join(autosave_dir, files[-1])

            try:
                txt = load_code(last_file)
            except Exception:
                txt = ""

            if not txt.strip():
                return

            tab_id = self.editor.new_tab(last_file, txt)
            self.editor.switch_to(tab_id)

            logger.info(f"Odzyskano plik z {last_file}")
        except Exception as e:
            logger.error(f"Błąd odzyskiwania autosave: {e}")

    # ------------------------------------------------------------
    #  UI BUILD
    # ------------------------------------------------------------

    def _build_ui(self) -> None:
        """
        FIX35: nowy układ – nagłówek z akcjami, pasek aktywności, panel plików,
        widok centralny + panel dolny (Kompilacja / Monitor portu), panel analizy,
        pasek stanu. self.notebook = ViewRouter (zgodny z dawnym ttk.Notebook).
        """
        from ui.layout import ActivityRail, BottomPanel, ViewRouter
        t = self.theme
        self._build_menu()
        self._build_toolbar()          # nagłówek (HeaderBar)
        self._build_statusbar()        # pasek stanu (pakowany na dole przed resztą)

        self.body = tk.Frame(self, bg=t['bg'])
        self.body.pack(fill='both', expand=True)

        self.notebook = ViewRouter(self.show_view, self.show_bottom)

        rail_items = [
            ("editor", "file", "Edytor", lambda: self.show_view("editor")),
            ("diff", "compare", "Porównanie (Ctrl+D)", lambda: self.show_view("diff")),
            ("setup", "setup", "Funkcja setup()", lambda: self.show_view("setup")),
            ("loop", "loop", "Funkcja loop()", lambda: self.show_view("loop")),
            ("ai_chat", "chat", "AI Chat", lambda: self.show_view("ai_chat")),
            ("ai_online", "cloud", "AI Online (OpenAI)", lambda: self.show_view("ai_online")),
            ("ai_local", "cpu", "AI lokalne (Ollama)", lambda: self.show_view("ai_local")),
        ]
        rail_bottom = [
            ("toggle_sidebar", "panel_left", "Pokaż / ukryj pliki projektu", self.toggle_sidebar),
            ("toggle_bottom", "panel_bottom", "Pokaż / ukryj panel dolny", self.toggle_bottom_panel),
            ("toggle_inspector", "panel_right", "Pokaż / ukryj analizę", self.toggle_inspector),
            ("theme", "sun", "Motyw jasny / ciemny (Ctrl+T)", self.toggle_theme),
        ]
        self.rail = ActivityRail(self.body, t, rail_items, rail_bottom)
        self.rail.pack(side='left', fill='y')

        self.hpane = tk.PanedWindow(self.body, orient='horizontal', bg=t['border'], bd=0,
                                    sashwidth=1, sashpad=0, showhandle=False, opaqueresize=True)
        self.hpane.pack(side='left', fill='both', expand=True)

        # --- panel plików projektu ---
        self.sidebar = tk.Frame(self.hpane, bg=t['bg2'])
        self.sidebar_title = tk.Label(self.sidebar, text="PLIKI PROJEKTU", bg=t['bg2'], fg=t['fg3'],
                                      font=self._ui_font(8, "bold"), anchor='w', padx=14, pady=8)
        self.sidebar_title.pack(fill='x')
        self.project_files = ProjectFilesPanel(self.sidebar, self.theme)
        self.project_files.set_open_callback(self.open_project_file)
        self.project_files.pack(fill='both', expand=True)
        self.hpane.add(self.sidebar, minsize=180, width=240, stretch="never")

        # --- środek: widoki + panel dolny ---
        self.vpane = tk.PanedWindow(self.hpane, orient='vertical', bg=t['border'], bd=0,
                                    sashwidth=1, sashpad=0, showhandle=False, opaqueresize=True)
        self.hpane.add(self.vpane, minsize=420, stretch="always")
        self.center_stack = tk.Frame(self.vpane, bg=t['bg'])
        self.vpane.add(self.center_stack, minsize=200, stretch="always")
        self.bottom_panel = BottomPanel(self.vpane, t, on_toggle=self.toggle_bottom_panel)
        self.vpane.add(self.bottom_panel, minsize=34, height=260, stretch="never")

        # --- panel analizy (prawy) ---
        self.inspector = tk.Frame(self.hpane, bg=t['bg2'])
        self.analysis = AnalysisPanel(self.inspector, self.theme, self.settings)
        self.analysis.goto_cb = self._goto_line
        self.analysis.pack(fill='both', expand=True)
        self.hpane.add(self.inspector, minsize=220, width=300, stretch="never")

        def center(key, title, label, icon):
            f = tk.Frame(self.center_stack, bg=t['bg'])
            self.notebook.add_view(key, f, title, label, icon, area="center")
            return f

        def bottom(key, title, label, icon):
            f = self.bottom_panel.add(key, label)
            self.notebook.add_view(key, f, title, label, icon, area="bottom")
            return f

        # Kolejność = dawne indeksy zakładek (0..8) – zachowana dla zgodności.
        ef = center("editor", "📝 Edytor", "Edytor", "file")
        self.editor = MultiFileEditor(ef, self.theme)
        self.editor.on_tab_change_cb = self._on_editor_tab_changed
        self.editor.on_save_request_cb = self._save_tab_by_id          # FIX31
        self.editor.on_mode_change_cb = self._on_editor_mode_changed   # FIX32
        self.editor.pack(fill='both', expand=True)

        sf = center("setup", "🚀 setup()", "setup()", "setup")
        self.setup_view = FunctionView(sf, self.theme, "setup")
        self.setup_view.pack(fill='both', expand=True)

        lf = center("loop", "🔄 loop()", "loop()", "loop")
        self.loop_view = FunctionView(lf, self.theme, "loop")
        self.loop_view.pack(fill='both', expand=True)

        cf = center("diff", "⚖️ Porównanie", "Porównanie", "compare")
        self.diff_view = DiffView(cf, self.theme)
        self.diff_view.pack(fill='both', expand=True)

        bf = bottom("build", "🛠️ Kompilacja", "KOMPILACJA", "wrench")
        self.build_panel = BuildPanel(bf, self.theme)
        self.build_panel.set_save_log_callback(self._save_last_build_log)
        self.build_panel.pack(fill='both', expand=True)
        self.build_panel.set_goto_callback(self._goto_file_line)
        self.build_panel.root = self

        smf = bottom("monitor", "📟 Monitor portu", "MONITOR PORTU", "terminal")
        self.serial_monitor_tab = SerialMonitorTab(smf, self.theme, self.settings, self)
        self.serial_monitor_tab.pack(fill='both', expand=True)

        aof = center("ai_online", "🤖 AI (Online)", "AI Online", "cloud")
        self.openai_tab = aof
        self.openai_panel = OpenAIPanel(
            aof,
            theme=self.theme,
            settings=self.settings,
            get_last_build_log_cb=self._get_last_cli_output,
            get_file_path_cb=self._ai_get_file_path,
            accent=self.theme.get('accent'),
            bg=self.theme.get('bg'),
            fg=self.theme.get('fg'),
        )
        self.openai_panel.pack(fill='both', expand=True)

        af = center("ai_local", "🤖 AI (Local)", "AI lokalne", "cpu")
        self.ai_panel = LocalAIPanel(af, self.theme, settings=self.settings)
        self.ai_panel.get_selection_cb = self._ai_get_selection
        self.ai_panel.get_file_cb = self._ai_get_file
        self.ai_panel.get_file_path_cb = self._ai_get_file_path
        self.ai_panel.pack(fill='both', expand=True)
        self.local_ai_panel = self.ai_panel

        ai_chat_frame = center("ai_chat", "💬 AI Chat", "AI Chat", "chat")

        def _local_ai_send(prompt: str) -> str:
            try:
                for name in ("send_prompt", "ask", "send"):
                    if hasattr(self.ai_panel, name):
                        return getattr(self.ai_panel, name)(prompt)
                return ""
            except Exception:
                return ""

        self.ai_chat_tab = AIChatTab(
            ai_chat_frame,
            theme=self.theme,
            settings=self.settings,
            get_last_build_log_cb=self._get_last_cli_output,
            get_selection_cb=self._ai_get_selection,
            get_file_cb=self._ai_get_file,
            get_file_path_cb=self._ai_get_file_path,
            local_ai_send_cb=_local_ai_send,
        )
        self.ai_chat_tab.pack(fill='both', expand=True)

        try:
            self.build_panel.set_ai_assistant(self.ai_chat_tab)
            self.build_panel.set_on_build_failed(self._on_build_failed_callback)
        except Exception:
            swallow('main_window')

        self.notebook.bind('<<NotebookTabChanged>>', self._on_tab)
        self.show_view("editor")
        self.bottom_panel.show("build")
        self._restore_panel_visibility()
        self._apply_theme()
        self._modernize_all()
        # okna dialogowe tworzone później też dostają nowy styl
        self.bind_class("Toplevel", "<Map>", self._modernize_toplevel, add="+")
        self.after(400, self._refresh_header_board)

    # ===================== FIX35: NAWIGACJA WIDOKÓW =====================

    def _build_menu(self) -> None:
        menu = tk.Menu(self, bg=self.theme.get('bg2', self.theme['bg']), fg=self.theme['fg'])
        self.config(menu=menu)

        # =========================================================================
        # MENU: PLIK
        # =========================================================================
        fm = tk.Menu(menu, tearoff=0,
                     bg=self.theme.get('bg2', self.theme['bg']),
                     fg=self.theme['fg'])

        fm.add_command(label="Nowy", command=self.new_file, accelerator="Ctrl+N")
        fm.add_command(label="Otwórz...", command=self.open_file, accelerator="Ctrl+O")
        fm.add_command(label="Zapisz", command=self.save_file, accelerator="Ctrl+S")
        fm.add_command(label="Zapisz jako...", command=self.save_as)
        fm.add_separator()

        self.recent_menu = tk.Menu(fm, tearoff=0,
                                   bg=self.theme.get('bg2', self.theme['bg']),
                                   fg=self.theme['fg'])
        fm.add_cascade(label="Ostatnie pliki", menu=self.recent_menu)
        self._update_recent_menu()

        fm.add_separator()
        fm.add_command(label="Zakończ", command=self._on_close)
        menu.add_cascade(label="Plik", menu=fm)

        # =========================================================================
        # MENU: EDYCJA
        # =========================================================================
        em = tk.Menu(menu, tearoff=0,
                     bg=self.theme.get('bg2', self.theme['bg']),
                     fg=self.theme['fg'])

        # FIX32: przełącznik trybu edycji
        self.edit_mode_var = tk.BooleanVar(value=False)
        em.add_checkbutton(label="Tryb edycji (odblokuj plik)", variable=self.edit_mode_var,
                           command=self._menu_toggle_edit_mode, accelerator="Ctrl+E")
        self.open_preview_var = tk.BooleanVar(value=bool(self.settings.get("open_files_in_preview", True)))
        em.add_checkbutton(label="Otwieraj pliki w trybie podglądu", variable=self.open_preview_var,
                           command=self._toggle_open_preview_default)
        self.save_before_build_var = tk.BooleanVar(value=bool(self.settings.get("save_before_build", True)))
        em.add_checkbutton(label="Zapisuj pliki przed kompilacją i wgraniem", variable=self.save_before_build_var,
                           command=self._toggle_save_before_build)
        em.add_separator()
        em.add_command(label="Cofnij", command=self._undo, accelerator="Ctrl+Z")
        em.add_command(label="Ponów", command=self._redo, accelerator="Ctrl+Y")
        em.add_separator()
        em.add_command(label="Znajdź/Zamień...", command=self._find, accelerator="Ctrl+F")
        em.add_separator()
        em.add_command(label="Zaznacz wszystko", command=self._select_all, accelerator="Ctrl+A")
        menu.add_cascade(label="Edycja", menu=em)

        # =========================================================================
        # MENU: WIDOK
        # =========================================================================
        vm = tk.Menu(menu, tearoff=0,
                     bg=self.theme.get('bg2', self.theme['bg']),
                     fg=self.theme['fg'])

        vm.add_command(label="Powiększ", command=self.zoom_in, accelerator="Ctrl++")
        vm.add_command(label="Zmniejsz", command=self.zoom_out, accelerator="Ctrl+-")
        vm.add_separator()

        self.autosave_var = tk.BooleanVar(value=bool(self.settings.get("autosave_enabled", False)))
        vm.add_checkbutton(label="Autosave", variable=self.autosave_var, command=self.toggle_autosave)

        vm.add_command(label="Przełącz motyw", command=self.toggle_theme, accelerator="Ctrl+T")
        menu.add_cascade(label="Widok", menu=vm)

        # =========================================================================
        # MENU: NARZĘDZIA  (TYLKO JEDNO!)
        # =========================================================================
        tools_menu = tk.Menu(menu, tearoff=0,
                             bg=self.theme.get('bg2', self.theme['bg']),
                             fg=self.theme['fg'])

        # --- wybór płytki / FQBN ---
        tools_menu.add_command(
            label="Wybierz płytkę ESP32 (FQBN)...",
            command=self._ui_select_fqbn
        )
        
        # W menu Narzędzia (tools_menu) - dodaj przed menu.add_cascade
        tools_menu.add_command(label="📟 Monitor portu szeregowego", command=self._open_serial_monitor)
        
        tools_menu.add_separator()
        # DODAJ PO TYM:
        tools_menu.add_command(label="🔍 Skanuj i dobierz FQBN", command=self.scan_and_fix_fqbn)
        tools_menu.add_command(label="🔄 Resetuj zapamiętaną płytkę", command=self.reset_fqbn)
        tools_menu.add_separator()

        # --- diff / walidacja / analiza ---
        tools_menu.add_command(label="Porównaj pliki...", command=self.compare_files, accelerator="Ctrl+D")
        tools_menu.add_command(label="Porównaj z bieżącym...", command=self.compare_current)
        tools_menu.add_separator()
        tools_menu.add_command(label="Sprawdź składnię", command=self._validate, accelerator="Ctrl+Shift+V")
        tools_menu.add_separator()
        tools_menu.add_command(label="Odśwież analizę", command=self.refresh, accelerator="F5")
        tools_menu.add_separator()
        
        tools_menu.add_separator()
        tools_menu.add_command(
            label="🔬 Zaawansowana walidacja (Ctrl+Shift+A)",
            command=self._advanced_validate_current
        )

        # --- logi ---
        tools_menu.add_command(label="📂 Otwórz folder logów", command=self._open_logs_folder)
        tools_menu.add_command(label="📄 Otwórz ostatni log", command=self._save_last_build_log)

        menu.add_cascade(label="Narzędzia", menu=tools_menu)

        # =========================================================================
        # MENU: POMOC
        # =========================================================================
        hm = tk.Menu(menu, tearoff=0,
                     bg=self.theme.get('bg2', self.theme['bg']),
                     fg=self.theme['fg'])

        hm.add_command(label="Skróty klawiaturowe", command=self._shortcuts)
        hm.add_command(label="O programie", command=self._about)
        menu.add_cascade(label="Pomoc", menu=hm)

        # =========================================================================
        # BINDY KLAWISZY
        # =========================================================================
        self.bind('<Control-n>', lambda e: self.new_file())
        self.bind('<Control-o>', lambda e: self.open_file())
        self.bind('<Control-s>', lambda e: self.save_file())
        self.bind('<Control-e>', lambda e: self.toggle_edit_mode())
        self.bind('<Control-f>', lambda e: self._find())
        self.bind('<Control-d>', lambda e: self.compare_files())
        self.bind('<Control-t>', lambda e: self.toggle_theme())
        self.bind('<Control-z>', lambda e: self._undo())
        self.bind('<Control-y>', lambda e: self._redo())
        self.bind('<Control-a>', lambda e: self._select_all())
        self.bind('<Control-plus>', lambda e: self.zoom_in())
        self.bind('<Control-minus>', lambda e: self.zoom_out())
        self.bind('<Control-equal>', lambda e: self.zoom_in())
        self.bind('<Control-Shift-V>', lambda e: self._validate())
        self.bind('<F5>', lambda e: self.refresh())
        self.bind('<Escape>', lambda e: self.notebook.select(0))
        self.bind('<Control-m>', lambda e: self._open_serial_monitor())
        self.bind('<Control-Shift-A>', lambda e: self._advanced_validate_current())
        
    def _on_build_failed_callback(self, log_text: str):
        """
        Wywoływane gdy kompilacja się nie powiedzie.

        Nowa wersja (FIX35+):
        - przełącza na zakładkę "💬 AI Chat"
        - dołącza log do czatu (bez auto-wysyłania)
        """
        try:
            simplified_log = self._simplify_build_log(log_text)

            # Przełącz na zakładkę AI Chat
            for i in range(self.notebook.index('end')):
                if "💬 AI Chat" in self.notebook.tab(i, "text"):
                    self.notebook.select(i)
                    break

            # Dołącz log do czatu
            if hasattr(self, 'ai_chat_tab') and hasattr(self.ai_chat_tab, 'on_build_failed'):
                self.ai_chat_tab.on_build_failed(simplified_log)

            self.set_status("💬 AI Chat: dołączono log błędu kompilacji")

        except Exception as e:
            try:
                self.set_status(f"AI Chat: błąd: {e}")
            except Exception:
                swallow('main_window')

    def _advanced_validate_current(self):
        """Uruchamia zaawansowaną walidację dla bieżącego pliku"""
        try:
            # Przełącz na zakładkę analizy
            for i in range(self.notebook.index('end')):
                if "📊 Analiza" in self.notebook.tab(i, "text"):
                    self.notebook.select(i)
                    break
        
            # Znajdź zakładkę zaawansowaną w AnalysisPanel
            if hasattr(self.analysis, 'nb'):
                for i in range(self.analysis.nb.index('end')):
                    if "🔬 Zaawansowana" in self.analysis.nb.tab(i, "text"):
                        # FIX35: panel analizy może być ukryty – pokaż go i wybierz sekcję
                        if not self._pane_visible(self.hpane, self.inspector):
                            self.toggle_inspector()
                        self.analysis.show_section(self.analysis.nb.tabs()[i])
                    
                        # Automatycznie uruchom walidację
                        if hasattr(self.analysis, '_run_advanced_validation'):
                            self.analysis._run_advanced_validation()
                        break
        except Exception as e:
            logger.error(f"Błąd uruchamiania zaawansowanej walidacji: {e}") 
            
    def _configure_advanced_validation(self):
        """Okno konfiguracji zaawansowanej walidacji"""
        win = tk.Toplevel(self)
        win.title("Konfiguracja zaawansowanej walidacji")
        win.geometry("400x300")
        win.configure(bg=self.theme['bg'])
        win.transient(self)
        win.grab_set()
    
        frame = tk.Frame(win, bg=self.theme['bg'])
        frame.pack(fill='both', expand=True, padx=10, pady=10)
    
        # Checkboxy dla poszczególnych modułów
        checks = [
            ("Sprawdzanie pinów", 'advanced_validation_check_pins'),
            ("Analiza pamięci", 'advanced_validation_check_memory'),
            ("Bezpieczeństwo ISR", 'advanced_validation_check_isr'),
            ("Wykrywanie antywzorców", 'advanced_validation_check_antipatterns'),
        ]
    
        vars = {}
        for label, key in checks:
            var = tk.BooleanVar(value=self.settings.get(key, True))
            vars[key] = var
            tk.Checkbutton(
                frame,
                text=label,
                variable=var,
                bg=self.theme['bg'],
                fg=self.theme['fg'],
                selectcolor=self.theme['bg2']
            ).pack(anchor='w', pady=2)
    
        # Checkbox dla auto-uruchamiania
        auto_var = tk.BooleanVar(value=self.settings.get('advanced_validation_auto_run', False))
        tk.Checkbutton(
            frame,
            text="Automatycznie po zmianie kodu",
            variable=auto_var,
            bg=self.theme['bg'],
            fg=self.theme['fg'],
            selectcolor=self.theme['bg2']
        ).pack(anchor='w', pady=5)
    
        # Przyciski
        btn_frame = tk.Frame(win, bg=self.theme['bg'])
        btn_frame.pack(fill='x', padx=10, pady=10)
    
        def save():
            for key, var in vars.items():
                self.settings.set(key, var.get())
            self.settings.set('advanced_validation_auto_run', auto_var.get())
            self.settings.save()
            win.destroy()
    
        tk.Button(
            btn_frame,
            text="Zapisz",
            command=save,
            bg=self.theme['accent'],
            fg='white'
        ).pack(side='right', padx=5)
    
        tk.Button(
            btn_frame,
            text="Anuluj",
            command=win.destroy,
            bg='#404040',
            fg=self.theme['fg']
        ).pack(side='right', padx=5)        

    def _build_toolbar(self) -> None:
        """FIX35: nagłówek z nazwą projektu, płytką/portem i akcjami (zamiast paska emoji)."""
        from ui.layout import HeaderBar
        actions = [
            ("open", "folder", "", self.open_file, "ghost"),
            ("save", "save", "", self.save_file, "ghost"),
            ("find", "search", "", self._find, "ghost"),
            ("validate", "check", "Sprawdź", self._validate, "outline"),
            ("compile", "wrench", "Kompiluj", self.compile_current, "outline"),
            ("upload", "upload", "Wgraj", self.upload_current, "primary"),
            ("monitor", "terminal", "", lambda: self.show_bottom("monitor"), "outline"),
        ]
        self.header = HeaderBar(self, self.theme, on_board=self._ui_select_fqbn, actions=actions)
        self.header.pack(fill='x', side='top')
        tips = {"open": "Otwórz (Ctrl+O)", "save": "Zapisz (Ctrl+S)", "find": "Znajdź (Ctrl+F)",
                "validate": "Sprawdź składnię (Ctrl+Shift+V)", "compile": "Kompiluj (Arduino CLI)",
                "upload": "Wgraj na płytkę", "monitor": "Monitor portu (Ctrl+M)"}
        for k, b in self.header.buttons.items():
            b.tooltip_text = tips.get(k, b.tooltip_text)
        self.header_sep = tk.Frame(self, bg=self.theme['border'], height=1)
        self.header_sep.pack(fill='x', side='top')
        self._toolbar = self.header
        self._build_buttons = [self.header.buttons["compile"], self.header.buttons["upload"]]

    def _tooltip(self, widget: tk.Widget, text: str) -> None:
        if not text:
            return

        tip = {"win": None}

        def _show(_e=None):
            try:
                if tip["win"] is not None:
                    return
                x = widget.winfo_rootx() + 10
                y = widget.winfo_rooty() + widget.winfo_height() + 6

                w = tk.Toplevel(self)
                w.wm_overrideredirect(True)
                w.attributes("-topmost", True)
                w.configure(bg=self.theme.get("bg3", self.theme["bg"]))

                lbl = tk.Label(
                    w,
                    text=text,
                    bg=self.theme.get("bg3", self.theme["bg"]),
                    fg=self.theme.get("fg", "white"),
                    bd=1,
                    relief="solid",
                    font=("Segoe UI", 9),
                    padx=6,
                    pady=3,
                )
                lbl.pack()

                w.geometry(f"+{x}+{y}")
                tip["win"] = w
            except Exception:
                swallow('main_window')

        def _hide(_e=None):
            nonlocal tip  # POPRAWIONE: dodano nonlocal
            try:
                if tip["win"] is not None:
                    tip["win"].destroy()
                    tip["win"] = None
            except Exception:
                tip["win"] = None

        widget.bind("<Enter>", _show)
        widget.bind("<Leave>", _hide)
        widget.bind("<ButtonPress>", _hide)

    def _build_statusbar(self) -> None:
        from ui.layout import StatusBar
        self.statusbar = StatusBar(self, self.theme)
        self.statusbar.pack(fill='x', side='bottom')
        self._statusbar = self.statusbar
        self.file_lbl = self.statusbar.file_lbl
        self.file_lbl.config(text="Nowy plik")
        self.valid_lbl = self.statusbar.valid_lbl
        self.validate_icon = self.statusbar.validate_lbl
        self.validate_icon.bind('<Button-1>', lambda e: self._advanced_validate_current())
        self._tooltip(self.validate_icon, "Zaawansowana walidacja (Ctrl+Shift+A)")
        self.pos_lbl = self.statusbar.pos_lbl
        self.pos_lbl.config(text="Ln 1, Kol 1")
        self.statusbar.set_mode(False)

    def _update_pos(self, event=None) -> None:
        """Aktualizuje Ln/Kol w pasku stanu."""
        try:
            w = None
            if hasattr(self.editor, "get_active_text_widget"):
                w = self.editor.get_active_text_widget()
            elif hasattr(self.editor, "editor") and hasattr(self.editor.editor, "text"):
                w = self.editor.editor.text
            if w is None:
                return
            ln, col = w.index("insert").split(".")
            if hasattr(self, "pos_lbl"):
                self.pos_lbl.config(text=f"Ln {int(ln)}, Kol {int(col) + 1}")
        except Exception:
            swallow('main_window')

    def _restore_settings(self) -> None:
        """Przywróć ustawienia"""
        geom = self.settings.get("window_geometry")
        if isinstance(geom, str) and geom:
            try:
                self.geometry(geom)
            except Exception:
                swallow('main_window')

        scaling = self.settings.get("ui_scaling")
        if isinstance(scaling, (int, float)) and scaling > 0:
            try:
                self.tk.call("tk", "scaling", float(scaling))
            except Exception:
                swallow('main_window')

        self.after(100, lambda: self.editor.set_font_size(self.settings.get('font_size', 11)))

    def _save_settings(self) -> None:
        """Zapisz ustawienia"""
        try:
            self.settings.set('window_geometry', self.geometry())
        except Exception:
            swallow('main_window')

        try:
            sc = float(self.tk.call("tk", "scaling"))
            self.settings.set("ui_scaling", sc)
        except Exception:
            swallow('main_window')

        try:
            self.settings.set('font_size', int(getattr(self.editor, "font_size", 11)))
        except Exception:
            swallow('main_window')

        try:
            if hasattr(self, "autosave_var"):
                self.settings.set("autosave_enabled", bool(self.autosave_var.get()))
        except Exception:
            swallow('main_window')

        self.settings.save()

    def _on_configure(self, e=None) -> None:
        if hasattr(self, '_save_job'):
            self.after_cancel(self._save_job)
        self._save_job = self.after(Config.SETTINGS_SAVE_DELAY_MS, self._save_settings)
       
    def _goto_line(self, ln: int) -> None:
        """Kompatybilność: skok tylko po linii w aktywnym pliku."""
        self.notebook.select(0)
        self.editor.goto_line(ln)

    def _goto_file_line(self, path: str, ln: int) -> None:
        """Skok do pliku i linii"""
        try:
            if path and isinstance(path, str):
                norm = path.replace("/", os.sep)
            else:
                norm = ""
        except Exception:
            norm = ""

        self._open_file_common(norm, goto_line=int(ln))
       
    def _on_tab(self, e=None) -> None:
        try:
            idx = self.notebook.index('current')
            if idx in [1, 2]:
                self.refresh()
        except Exception:
            swallow('main_window')

    def _on_editor_change(self, e=None) -> None:
        """KeyRelease handler dla głównego edytora"""
        try:
            self._update_pos()

            if getattr(self, "_analysis_job", None):
                try:
                    self.after_cancel(self._analysis_job)
                except Exception:
                    swallow('main_window')

            self._analysis_job = self.after(Config.ANALYSIS_DEBOUNCE_MS, self.refresh)
        except Exception:
            swallow('main_window')

    def _on_editor_tab_changed(self, tab_id: str, path: str | None = None) -> None:
        """Callback z MultiFileEditor."""
        try:
            self.refresh()
        except Exception as e:
            logger.debug(f"on_editor_tab_changed error: {e}")
        self._refresh_file_chrome()
        try:
            self.file_lbl.config(text=os.path.basename(path) if path else "Nowy plik")
            self.project_files.set_active(path)
        except Exception:
            swallow('main_window')
        self.after(20, self._bind_editor_events)
        self.after(40, self._update_pos)
        self.after(70, self._force_highlight_now)

    # ===================== FIX32: TRYB EDYCJI =====================

    def toggle_edit_mode(self) -> None:
        try:
            self.editor.toggle_edit_mode()
        except Exception as e:
            logger.error(f"toggle_edit_mode: {e}")

    def _menu_toggle_edit_mode(self) -> None:
        try:
            self.editor.set_edit_mode(bool(self.edit_mode_var.get()))
        except Exception as e:
            logger.error(f"_menu_toggle_edit_mode: {e}")

    def _toggle_open_preview_default(self) -> None:
        self.settings.set("open_files_in_preview", bool(self.open_preview_var.get()))
        self.settings.save()

    def _on_editor_mode_changed(self, editable: bool) -> None:
        try:
            if hasattr(self, "edit_mode_var"):
                self.edit_mode_var.set(bool(editable))
        except Exception:
            swallow('main_window')
        try:
            self.statusbar.set_mode(bool(editable))
        except Exception:
            swallow('main_window')
        try:
            self.set_status("" if editable else "Ctrl+E – edycja")
        except Exception:
            swallow('main_window')
       
    def _undo(self) -> None:
        """Cofnij"""
        try:
            w = self.focus_get()
            if w is not None and hasattr(w, "edit_undo"):
                w.edit_undo()
                return
        except tk.TclError:
            return
        except Exception:
            swallow('main_window')

        try:
            self.editor.editor.text.edit_undo()
        except Exception:
            swallow('main_window')

    def _redo(self) -> None:
        """Ponów"""
        try:
            w = self.focus_get()
            if w is not None and hasattr(w, "edit_redo"):
                w.edit_redo()
                return
        except tk.TclError:
            return
        except Exception:
            swallow('main_window')

        try:
            self.editor.editor.text.edit_redo()
        except Exception:
            swallow('main_window')

    def _select_all(self) -> None:
        try:
            self.editor.editor.text.tag_add('sel', '1.0', 'end')
        except Exception:
            swallow('main_window')
        return 'break'
       
    def _find(self) -> None:
        """Otwiera FindDialog dla AKTYWNEGO edytora (aktywny tab)."""
        try:
            FindDialog(self, self.editor, self.theme)
        except Exception as e:
            try:
                logger.error(f"_find error: {e}")
            except Exception:
                swallow('main_window')

    def _validate(self) -> None:
        """Waliduj składnię"""
        try:
            code = self.editor.editor.get_content()
            validator = SyntaxValidator()
            is_valid = validator.validate(code)
           
            if is_valid and not validator.warnings:
                self.valid_lbl.config(text="✓ Składnia OK")
                messagebox.showinfo("Walidacja", "Kod jest poprawny!")
            else:
                errors = len(validator.errors)
                warnings = len(validator.warnings)
                self.valid_lbl.config(text=f"❌ {errors} błędów, ⚠️ {warnings} ostrzeżeń")
               
                msg = "Wyniki walidacji:\n\n"
                if validator.errors:
                    msg += "❌ BŁĘDY:\n"
                    for err in validator.errors[:5]:
                        msg += f"  Linia {err.line}: {err.message}\n"
                if validator.warnings:
                    msg += "\n⚠️ OSTRZEŻENIA:\n"
                    for warn in validator.warnings[:5]:
                        msg += f"  Linia {warn.line}: {warn.message}\n"
                       
                messagebox.showwarning("Walidacja", msg)
        except Exception as e:
            logger.error(f"Błąd walidacji: {e}")
       
    def zoom_in(self) -> None:
        try:
            if self.editor.font_size < Config.MAX_FONT_SIZE:
                self.editor.set_font_size(self.editor.font_size + 1)
        except Exception:
            swallow('main_window')
           
    def zoom_out(self) -> None:
        try:
            if self.editor.font_size > Config.MIN_FONT_SIZE:
                self.editor.set_font_size(self.editor.font_size - 1)
        except Exception:
            swallow('main_window')

    def toggle_autosave(self) -> None:
        """Włącz/wyłącz autosave"""
        enabled = bool(self.autosave_var.get()) if hasattr(self, "autosave_var") else True
        self.settings.set("autosave_enabled", enabled)
        self.settings.save()

        try:
            if hasattr(self.editor, "autosave") and self.editor.autosave:
                self.editor.autosave.stop()
                self.editor.autosave = None
        except Exception:
            swallow('main_window')

        if enabled:
            try:
                self.editor._setup_autosave()
            except Exception:
                swallow('main_window')

        self.valid_lbl.config(text=f"Autosave: {'ON' if enabled else 'OFF'}")

    def compare_files(self) -> None:
        f1 = filedialog.askopenfilename(title="Wybierz pierwszy plik",
            filetypes=[("Arduino", "*.ino"), ("C++", "*.cpp *.h"), ("Wszystkie", "*.*")])
        if not f1: return
       
        f2 = filedialog.askopenfilename(title="Wybierz drugi plik",
            initialdir=os.path.dirname(f1),
            filetypes=[("Arduino", "*.ino"), ("C++", "*.cpp *.h"), ("Wszystkie", "*.*")])
        if not f2: return
       
        try:
            from core.file_io import MAX_COMPARE_BYTES, read_text_file
            c1 = read_text_file(f1, max_bytes=MAX_COMPARE_BYTES).text
            c2 = read_text_file(f2, max_bytes=MAX_COMPARE_BYTES).text
            self.diff_view.compare(c1, c2, f1, f2)
            self.notebook.select(3)
            logger.info(f"Porównano pliki: {f1} i {f2}")
        except Exception as e:
            logger.error(f"Błąd porównywania plików: {e}")
            messagebox.showerror("Błąd", str(e))
           
    def compare_current(self) -> None:
        try:
            if not self.editor.editor.get_content().strip():
                messagebox.showwarning("Uwaga", "Brak kodu do porównania")
                return
               
            f2 = filedialog.askopenfilename(title="Wybierz plik do porównania",
                filetypes=[("Arduino", "*.ino"), ("C++", "*.cpp *.h"), ("Wszystkie", "*.*")])
            if not f2: return
           
            c1 = self.editor.editor.get_content()
            from core.file_io import MAX_COMPARE_BYTES, read_text_file
            c2 = read_text_file(f2, max_bytes=MAX_COMPARE_BYTES).text
            name1 = self.current_file or "Bieżący plik"
            self.diff_view.compare(c1, c2, name1, f2)
            self.notebook.select(3)
        except Exception as e:
            logger.error(f"Błąd porównywania: {e}")
            messagebox.showerror("Błąd", str(e))
           
    def refresh(self) -> None:
        try:
            if hasattr(self, 'project_files') and self.current_file and os.path.exists(self.current_file):
                self.project_files.set_folder(os.path.dirname(self.current_file))
        except Exception:
            swallow('main_window')

        try:
            code = self.editor.editor.get_content()
            self.analyzer.analyze(code)
            self.analysis.analyze(code)
            self.setup_view.set_function(self.analyzer.setup_func)
            self.loop_view.set_function(self.analyzer.loop_func)
        except Exception as e:
            logger.error(f"Błąd odświeżania: {e}")


    def compile_current(self) -> None:
        """Kompiluj aktualny projekt (delegacja do BuildController)."""
        try:
            self.build_controller.compile_current()
        except Exception:
            swallow('main_window')


    # ===================== FIX34: BLOKADA OPERACJI BUILD =====================

    def is_build_busy(self) -> bool:
        return bool(getattr(self, "_build_busy", None))

    def _notify_build_busy(self) -> None:
        kind = getattr(self, "_build_busy", "") or "operacja"
        msg = f"⏳ Trwa {kind} – poczekaj na zakończenie."
        try:
            self.set_status(msg)
        except Exception:
            swallow('main_window')
        try:
            self.build_panel.append_output(msg)
        except Exception:
            swallow('main_window')

    def _begin_build(self, kind: str) -> bool:
        """Rezerwuje arduino-cli dla jednej operacji. False = coś już trwa."""
        if self.is_build_busy():
            self._notify_build_busy()
            return False
        self._build_busy = kind
        self._set_build_buttons_state("disabled")
        return True

    def _end_build(self) -> None:
        self._build_busy = None
        self._set_build_buttons_state("normal")

    def _set_build_buttons_state(self, state: str) -> None:
        for b in getattr(self, "_build_buttons", []):
            try:
                b.configure(state=state)
            except Exception:
                swallow('main_window')

    def upload_current(self) -> None:
        """Upload przez Arduino CLI (compile → upload). Tu tylko to, co wymaga okna:
        zapis plików, wybór portu i walidacja FQBN; resztę robi BuildController.upload()."""
        # FIX34: jedna operacja arduino-cli naraz
        if self.is_build_busy():
            self._notify_build_busy()
            return
        # FIX36: wgrywamy to, co widać w edytorze – najpierw zapis
        ok_save, saved_before = self._save_before_build("wgrywanie")
        if not ok_save:
            return
        try:
            self.notebook.select(4)
        except Exception:
            swallow('main_window')

        # 1) Wybór portu
        self.build_panel.start_busy("🔍 Skanowanie portów...")
        self.update_idletasks()
        port = self._select_port_dialog()
        self.build_panel.stop_busy("Gotowy")
        if not port:
            self.build_panel.append_output("❌ Anulowano wybór portu")
            return
        self.settings.set("last_port", port)

        # 2) FQBN (z automatyczną korektą pod wykryty port)
        fqbn = self._get_default_fqbn()
        try:
            validated_fqbn = self._validate_fqbn_before_upload(port, fqbn)
            if validated_fqbn != fqbn:
                self.settings.set("default_fqbn", validated_fqbn)
                self.settings.save()
                self.build_panel.append_output(f"✅ Automatycznie poprawiono FQBN na: {validated_fqbn}")
                fqbn = validated_fqbn
        except Exception as e:
            logger.error(f"Błąd walidacji FQBN: {e}")

        # 3) Kompilacja + wgranie
        self.build_controller.upload(port, fqbn, self._get_sketch_target(), saved_before)

    def _shortcuts(self) -> None:
        msg = """⌨️ SKRÓTY KLAWIATUROWE

      📁Plik:
        Ctrl+N     Nowy plik
        Ctrl+O     Otwórz
        Ctrl+S     Zapisz

     ✏️ Edycja:
        Ctrl+Z     Cofnij
        Ctrl+Y     Ponów
        Ctrl+F     Znajdź/Zamień
        Ctrl+A     Zaznacz wszystko

     👁️ Widok:
        Ctrl++     Powiększ
        Ctrl+-     Zmniejsz
        Ctrl+T     Przełącz motyw

     🔧 Narzędzia:
        Ctrl+D     Porównaj pliki
        Ctrl+Shift+V   Sprawdź składnię
        F5         Odśwież analizę
        Esc        Zamknij zakładkę

     🖱️ Nawigacja:
        Dwuklik    Idź do linii (panel analizy)
        """
        messagebox.showinfo("Skróty klawiaturowe", msg)
       
    def _about(self) -> None:
        msg = f"""StudioINOcompare

Edytor szkiców Arduino / ESP32: edycja wielu plików, porównywanie wersji,
analiza kodu, kompilacja i wgrywanie przez arduino-cli,
monitor portu szeregowego i asystent AI.

Wersja: {VERSION}
Historia zmian: CHANGELOG.md"""
        messagebox.showinfo("O programie", msg)

    def _on_close(self) -> None:
        # FIX31: pytamy o WSZYSTKIE zmodyfikowane zakładki; nieudany zapis
        # przerywa zamykanie zamiast po cichu porzucać zmiany.
        try:
            dirty = self._modified_tab_ids()
            if dirty:
                names = []
                for tid in dirty:
                    t = self.editor.tabs.get(tid)
                    names.append(os.path.basename(t.path) if t is not None and t.path else "Nowy (bez nazwy)")
                res = messagebox.askyesnocancel(
                    "Zamknij",
                    "Niezapisane zmiany w plikach:\n\n  • " + "\n  • ".join(names)
                    + "\n\nZapisać przed zamknięciem?",
                )
                if res is None:
                    return
                if res:
                    for tid in dirty:
                        if not self._save_tab_by_id(tid):
                            return
        except Exception as e:
            logger.error(f"_on_close: {e}")
           
        # Wyłącz monitor jeśli jest aktywny
        try:
            if hasattr(self, 'serial_monitor_tab') and self.serial_monitor_tab:
                self.serial_monitor_tab._disconnect()
        except Exception:
            swallow('main_window')
        
        try:
            if hasattr(self.editor, 'autosave') and self.editor.autosave:
                self.editor.autosave.stop()
        except Exception:
            swallow('main_window')
       
        self._save_settings()
        try:
            self.settings.flush()  # FIX31: wymuszony zapis ustawień przy zamknięciu
        except Exception:
            swallow('main_window')
        logger.info("Aplikacja zamknięta")
        self.destroy()

           
    def _open_network_test_window(self):
        """Okno testu sieci"""
        try:
            NetworkTestDialog(self)
        except Exception as e:
            try:
                messagebox.showerror("Sieć", f"Nie udało się otworzyć okna testu sieci.\n\n{e}")
            except Exception:
                swallow('main_window')
               
    def _get_active_text(self):
        """
        Zwraca AKTYWNY widget tk.Text z bieżącej zakładki.
        To jest jedyne poprawne źródło dla:
        - ln/col
        - selection
        - undo/redo
        - event bindingów
        """
        try:
            # 1) preferowane API MultiFileEditor
            if hasattr(self.editor, "get_active_text_widget"):
                w = self.editor.get_active_text_widget()
                if w:
                    return w
        except Exception:
            swallow('main_window')

        try:
            # 2) fallback na focus (jeśli focus jest w Text)
            w = self.focus_get()
            if isinstance(w, tk.Text):
                return w
        except Exception:
            swallow('main_window')

        """Podpina eventy do aktywnego Text widgetu w MultiFileEditor."""
        try:
            w = None

            if hasattr(self.editor, "get_active_text_widget"):
                w = self.editor.get_active_text_widget()

            if w is None and hasattr(self.editor, "editor") and hasattr(self.editor.editor, "text"):
                w = self.editor.editor.text

            if w is None:
                return

            # Podpinamy eventy (bez kasowania innych)
            w.bind("<KeyRelease>", self._on_editor_change, add="+")
            w.bind("<ButtonRelease-1>", self._update_pos, add="+")

            # update pozycji przy wejściu w widget
            w.bind("<FocusIn>", self._update_pos, add="+")

        except Exception:
            swallow('main_window')
           
    def _bind_editor_events(self) -> None:
        """Podpina eventy do aktywnego Text widgetu w MultiFileEditor."""
        try:
            w = None

            if hasattr(self.editor, "get_active_text_widget"):
                w = self.editor.get_active_text_widget()

            if w is None and hasattr(self.editor, "editor") and hasattr(self.editor.editor, "text"):
                w = self.editor.editor.text

            if w is None:
                return

            # Dodajemy nasze callbacki bez usuwania istniejących bindingów widgetu.
            w.bind("<KeyRelease>", self._on_editor_change, add="+")
            w.bind("<ButtonRelease-1>", self._update_pos, add="+")
            w.bind("<FocusIn>", self._update_pos, add="+")

        except Exception as exc:
            logger.debug(f"_bind_editor_events error: {exc}")

    def _force_highlight_now(self) -> None:
        """Wymusza pełne kolorowanie składni aktywnej zakładki.

        Pełny przebieg jest celowy: metoda jest używana po otwarciu pliku,
        zmianie zakładki i odświeżeniu UI, czyli w momentach, kiedy cache
        widocznego obszaru może być już nieaktualny.
        """
        try:
            ed = None

            if hasattr(self.editor, "get_active_editor"):
                try:
                    ed = self.editor.get_active_editor()
                except Exception:
                    ed = None

            if ed is None and hasattr(self.editor, "editor"):
                ed = self.editor.editor

            if ed is None or not hasattr(ed, "hl"):
                return

            try:
                ed.hl.invalidate()
            except Exception:
                swallow('main_window')

            try:
                ed.hl.highlight(force=True)
            except TypeError:
                # zgodność z ewentualnym starszym SyntaxHL
                ed.hl.highlight()

        except Exception as exc:
            logger.debug(f"_force_highlight_now error: {exc}")


    def _open_serial_monitor(self):
        """Otwiera monitor portu szeregowego w zakładce"""
        try:
            if not HAS_PYSERIAL and is_frozen():
                messagebox.showerror("Brak pyserial", "W tej wersji programu brakuje biblioteki pyserial "
                                     "(monitor portu). Zainstaluj ponownie program lub uruchom wersję z Pythona.")
                return
            if not HAS_PYSERIAL:
                if messagebox.askyesno("Brak pyserial", 
                                       "Monitor portów wymaga biblioteki pyserial.\n\n"
                                       "Czy zainstalować teraz (pip install pyserial)?"):
                    try:
                        subprocess.run([sys.executable, "-m", "pip", "install", "pyserial"], 
                                     check=True, capture_output=True)
                        messagebox.showinfo("Sukces", "Zainstalowano pyserial. Uruchom ponownie aplikację.")
                    except Exception as e:
                        messagebox.showerror("Błąd", f"Nie udało się zainstalować:\n{e}")
                return
        
            # Znajdź zakładkę monitora
            for i in range(self.notebook.index('end')):
                tab_text = self.notebook.tab(i, "text")
                if "📟 Monitor" in tab_text:
                    self.notebook.select(i)
                    return
        
            # Jeśli zakładka nie istnieje (awaryjnie - powinna istnieć)
            messagebox.showwarning("Uwaga", "Zakładka monitora nie istnieje. Spróbuj zrestartować aplikację.")
        
        except Exception as e:
            messagebox.showerror("Błąd", f"Nie można otworzyć monitora:\n{e}")
            logger.error(f"Błąd otwierania monitora: {e}")

if __name__ == "__main__":
    try:
        app = ArduinoEditor()
        app.mainloop()
    except Exception as e:
        logger.critical(f"Krytyczny błąd aplikacji: {e}", exc_info=True)
        raise
