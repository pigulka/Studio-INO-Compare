#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Panel AI (online) – wysyła zapytania do OpenAI API"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import queue
import os
from typing import Dict, Optional, Callable, Tuple

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from core.config import SettingsManager


def openai_responses_request(api_key: str, model: str, prompt: str, timeout_s: int = 120) -> Tuple[str, Optional[Dict[str, int]]]:
    """Zapytanie do OpenAI przez wspólny silnik AI (core.ai.engine). Zgłasza RuntimeError przy błędzie."""
    from core.ai.engine import OpenAIBackend
    res = OpenAIBackend(api_key, model, timeout=timeout_s).ask(
        prompt, None,
        "Jesteś pomocnym asystentem programowania Arduino. Odpowiadaj po polsku, konkretnie i zwięźle.")
    if not res.ok:
        raise RuntimeError(res.error)
    return res.text, res.usage


class OpenAIPanel(tk.Frame):
    """Panel AI (online) – wysyła zapytania do OpenAI API"""

    AVAILABLE_MODELS = [
        "gpt-5.4-mini",  # domyślny model ONLINE
        "gpt-5-mini",      # zgodność / starszy wybór
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4-turbo-preview",
        "gpt-4",
        "gpt-3.5-turbo",
    ]
    
    DEFAULT_MODEL = "gpt-5.4-mini"

    def __init__(self, master, theme, settings: 'SettingsManager', 
                 get_last_build_log_cb: Optional[Callable] = None,
                 get_file_path_cb: Optional[Callable] = None,
                 accent: str = "#007acc",
                 bg: str = "#1e1e1e",
                 fg: str = "#d4d4d4"):
        """
        Inicjalizacja panelu OpenAI.
        """
        super().__init__(master, bg=bg)
        
        self.theme = theme
        self.settings = settings
        self.get_last_build_log_cb = get_last_build_log_cb
        self.get_file_path_cb = get_file_path_cb
        
        self.accent = accent
        self.bg = bg
        self.fg = fg
        self.bg2 = theme.get('bg2', '#252526')
        
        self._worker = None
        self._queue = queue.Queue()
        
        self._build_ui()
        self.after(100, self._poll_queue)
        
    def _build_ui(self):
        """Buduje interfejs użytkownika"""
        
        # ===== GÓRNY PASEK =====
        top = tk.Frame(self, bg=self.bg)
        top.pack(fill='x', padx=8, pady=6)
        
        tk.Label(
            top, 
            text="🤖 AI (Online / OpenAI)", 
            bg=self.bg, 
            fg=self.fg, 
            font=("Segoe UI", 11, "bold")
        ).pack(side='left')
        
        # ===== PANEL KONFIGURACJI =====
        cfg = tk.Frame(self, bg=self.bg2)
        cfg.pack(fill='x', padx=8, pady=(0, 8))
        
        # API Key
        tk.Label(cfg, text="API key:", bg=self.bg2, fg=self.fg).grid(
            row=0, column=0, sticky='w', padx=(8, 6), pady=6
        )
        
        self.api_key_var = tk.StringVar(value=self.settings.get('openai_api_key', ''))
        self.api_key_entry = tk.Entry(
            cfg, 
            textvariable=self.api_key_var, 
            show="*", 
            width=48,
            bg=self.theme.get('edit_bg', '#333333'), 
            fg=self.fg, 
            insertbackground=self.fg
        )
        self.api_key_entry.grid(row=0, column=1, sticky='w', padx=(0, 8), pady=6)
        
        # Model - Combobox z listą modeli
        tk.Label(cfg, text="Model:", bg=self.bg2, fg=self.fg).grid(
            row=0, column=2, sticky='w', padx=(8, 6), pady=6
        )
        
        current_model = self.settings.get('openai_model', self.DEFAULT_MODEL)
        self.model_var = tk.StringVar(value=current_model)
        self.model_combo = ttk.Combobox(
            cfg, 
            textvariable=self.model_var,
            values=self.AVAILABLE_MODELS,
            width=20,
            state='normal'
        )
        self.model_combo.grid(row=0, column=3, sticky='w', padx=(0, 8), pady=6)
        
        # Przycisk Zapisz
        save_btn = tk.Button(
            cfg, 
            text="Zapisz", 
            command=self._save_cfg, 
            bg=self.accent, 
            fg="white", 
            relief='flat',
            cursor='hand2'
        )
        save_btn.grid(row=0, column=4, sticky='e', padx=(8, 8), pady=6)
        
        cfg.grid_columnconfigure(1, weight=1)
        
        # ===== OPCJE =====
        opts = tk.Frame(self, bg=self.bg)
        opts.pack(fill='x', padx=8, pady=(0, 8))
        
        # Tryb analizy
        tk.Label(opts, text="Tryb:", bg=self.bg, fg=self.fg).pack(side='left')
        
        self.mode_var = tk.StringVar(value="Analiza kompilacji / błędów")
        modes = [
            "Analiza kompilacji / błędów",
            "Refactor / porządek kodu",
            "Pisz funkcję / fragment kodu",
            "Wyjaśnij (dla mnie) co się dzieje w kodzie",
            "Optymalizacja pamięci",
            "Debugowanie",
        ]
        self.mode_combo = ttk.Combobox(
            opts, 
            values=modes, 
            textvariable=self.mode_var, 
            state='readonly', 
            width=32
        )
        self.mode_combo.pack(side='left', padx=6)
        
        # Checkbox dołączania kontekstu
        self.include_context_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opts, 
            text="Dołącz bieżący plik (kontekst)",
            variable=self.include_context_var, 
            bg=self.bg, 
            fg=self.fg,
            selectcolor=self.bg2, 
            activebackground=self.bg
        ).pack(side='left', padx=10)
        
        # ===== SZYBKIE PRZYCISKI =====
        quick = tk.Frame(self, bg=self.bg)
        quick.pack(fill='x', padx=8, pady=(0, 8))
        
        def _btn(text, cmd):
            b = tk.Button(
                quick, 
                text=text, 
                command=cmd, 
                bg=self.bg2, 
                fg=self.fg, 
                relief='flat', 
                padx=8, 
                pady=4,
                cursor='hand2'
            )
            b.pack(side='left', padx=4)
            return b
        
        _btn("📌 Wklej zaznaczenie", self._paste_selection)
        _btn("📄 Wklej cały plik", self._paste_current_file)
        _btn("📂 Wczytaj plik…", self._load_file_dialog)
        _btn("🗂️ Wczytaj folder…", self._load_folder_dialog)
        
        # Przycisk wklejania logu
        last_btn = tk.Button(
            opts, 
            text="📋 Wklej ostatni log kompilacji", 
            command=self._paste_last_log,
            bg=self.bg2, 
            fg=self.fg,
            relief='flat',
            cursor='hand2'
        )
        last_btn.pack(side='right', padx=(6, 0))
        
        # Przycisk wysyłania
        self.send_btn = tk.Button(
            opts, 
            text="🚀 Wyślij do AI", 
            command=self._send, 
            bg=self.accent, 
            fg="white",
            relief='flat',
            padx=15,
            cursor='hand2'
        )
        self.send_btn.pack(side='right')
        
        # ===== PANEL GŁÓWNY (WEJŚCIE/WYJŚCIE) =====
        mid = tk.PanedWindow(self, orient='vertical', sashrelief='flat', bg=self.bg)
        mid.pack(fill='both', expand=True, padx=8, pady=(0, 8))
        
        # Panel wejściowy
        inp = tk.Frame(mid, bg=self.bg)
        tk.Label(inp, text="📝 Wejście (log / pytanie):", bg=self.bg, fg=self.fg).pack(anchor='w')
        
        self.in_text = scrolledtext.ScrolledText(
            inp, 
            height=10, 
            bg=self.theme.get('edit_bg', '#252526'),
            fg=self.fg, 
            insertbackground=self.fg, 
            wrap='word',
            font=('Consolas', 10)
        )
        self.in_text.pack(fill='both', expand=True)
        
        # Panel wyjściowy
        out = tk.Frame(mid, bg=self.bg)
        tk.Label(out, text="🤖 Odpowiedź AI:", bg=self.bg, fg=self.fg).pack(anchor='w', pady=(6,0))
        
        self.out_text = scrolledtext.ScrolledText(
            out, 
            height=12, 
            bg=self.theme.get('read_bg', '#1b1b1b'),
            fg=self.fg, 
            insertbackground=self.fg, 
            wrap='word',
            font=('Consolas', 10),
            state='normal'
        )
        self.out_text.pack(fill='both', expand=True)
        
        mid.add(inp, stretch="always")
        mid.add(out, stretch="always")
        
        # Status
        self.status_var = tk.StringVar(value="Gotowy")
        status_bar = tk.Label(
            self, 
            textvariable=self.status_var,
            bg=self.bg2, 
            fg=self.fg, 
            anchor='w', 
            padx=10,
            font=('Segoe UI', 9)
        )
        status_bar.pack(fill='x', side='bottom')
        
        # Informacja powitalna
        self._append_out(
            "Wskazówka: wklej log kompilacji (Ctrl+V) lub kliknij 'Wklej ostatni log kompilacji', "
            "a AI spróbuje wskazać przyczynę błędu i podać konkretne kroki naprawy.\n\n"
            "Najpierw wpisz swój klucz API OpenAI w polu powyżej i kliknij 'Zapisz'.\n"
        )
    
    def _save_cfg(self):
        """Zapisuje ustawienia API"""
        api_key = self.api_key_var.get().strip()
        model = self.model_var.get().strip() or self.DEFAULT_MODEL
        
        self.settings.set('openai_api_key', api_key)
        self.settings.set('openai_model', model)
        self.settings.save()
        
        where = getattr(self.settings, "last_secret_storage", "") or "ustawienia"
        self.status_var.set("✅ Ustawienia zapisane")
        messagebox.showinfo("Zapisano", f"Ustawienia API zostały zapisane.\n\nKlucz API: {where}.")
    
    def _paste_last_log(self):
        """Wkleja ostatni log kompilacji"""
        if callable(self.get_last_build_log_cb):
            last_log = self.get_last_build_log_cb() or ""
            if last_log.strip():
                self.in_text.delete('1.0', 'end')
                self.in_text.insert('1.0', last_log.strip())
                self.status_var.set("📋 Wklejono ostatni log kompilacji")
                return
        
        self.status_var.set("⚠️ Brak logu kompilacji")
        messagebox.showwarning("Brak logu", "Nie ma jeszcze zapisanego logu kompilacji.")
    
    def _paste_selection(self):
        """Wkleja zaznaczony tekst"""
        self._append_out("Funkcja w przygotowaniu...\n")
    
    def _paste_current_file(self):
        """Wkleja zawartość bieżącego pliku"""
        self._append_out("Funkcja w przygotowaniu...\n")
    
    def _load_file_dialog(self):
        """Wczytuje plik z dysku"""
        filename = filedialog.askopenfilename(
            title="Wybierz plik do analizy",
            filetypes=[
                ("Pliki Arduino", "*.ino *.cpp *.c *.h"),
                ("Pliki tekstowe", "*.txt"),
                ("Wszystkie pliki", "*.*")
            ]
        )
        if filename:
            try:
                from core.file_io import MAX_AI_FILE_BYTES, read_text_file
                content = read_text_file(filename, max_bytes=MAX_AI_FILE_BYTES).text
                
                self.in_text.delete('1.0', 'end')
                self.in_text.insert('1.0', f"# Plik: {os.path.basename(filename)}\n\n{content}")
                self.status_var.set(f"📂 Wczytano: {os.path.basename(filename)}")
            except Exception as e:
                messagebox.showerror("Błąd", f"Nie można odczytać pliku:\n{e}")
    
    def _load_folder_dialog(self):
        """Wczytuje folder projektu"""
        messagebox.showinfo("Informacja", "Funkcja w przygotowaniu...")
    
    def _send(self):
        """Wysyła zapytanie do OpenAI"""
        api_key = self.api_key_var.get().strip()
        if not api_key:
            messagebox.showerror("Brak klucza", "Wpisz klucz API OpenAI w polu 'API key' i kliknij 'Zapisz'.")
            return
        
        user_text = self.in_text.get('1.0', 'end-1c').strip()
        if not user_text:
            messagebox.showwarning("Brak treści", "Wpisz lub wklej treść zapytania.")
            return
        
        from core.ai.privacy import ensure_online_consent
        if not ensure_online_consent(self.settings):
            self.status_var.set("Anulowano – nic nie wysłano")
            return

        model = self.model_var.get().strip() or self.DEFAULT_MODEL
        
        self.status_var.set("⏳ Wysyłanie...")
        self._append_out(f"\n---\n[WYSYŁAM] model={model}\n")
        
        # Wyłącz przycisk
        self.send_btn.config(state='disabled')
        
        # Uruchom wątek
        thread = threading.Thread(
            target=self._worker_send,
            args=(api_key, model, user_text),
            daemon=True
        )
        thread.start()
    
    def _worker_send(self, api_key: str, model: str, prompt: str):
        """Wątek wysyłający zapytanie do OpenAI - używa poprawnej funkcji"""
        try:
            # UŻYJ POPRAWNEJ FUNKCJI
            reply, usage = openai_responses_request(api_key, model, prompt)
            
            self._queue.put(("response", reply))
            if usage:
                self._queue.put(("status", f"✅ Gotowe (tokens: {usage.get('total_tokens')})"))
            else:
                self._queue.put(("status", "✅ Gotowe"))
            
        except Exception as e:
            self._queue.put(("response", f"❌ BŁĄD: {str(e)}"))
            self._queue.put(("status", "❌ Błąd"))
        finally:
            self._queue.put(("done", None))
    
    def _poll_queue(self):
        """Odczytuje kolejki z wątku"""
        try:
            while True:
                msg_type, value = self._queue.get_nowait()
                
                if msg_type == "response":
                    self._append_out("\n" + value + "\n")
                elif msg_type == "status":
                    self.status_var.set(value)
                elif msg_type == "done":
                    self.send_btn.config(state='normal')
                    
        except queue.Empty:
            pass
        
        self.after(100, self._poll_queue)
    
    def _append_out(self, text: str):
        """Dodaje tekst do okna wyjściowego"""
        self.out_text.insert('end', text)
        self.out_text.see('end')
    
    def analyze_text(self, text: str, mode: str = "Analiza kompilacji / błędów"):
        """Analizuje podany tekst (API dla innych modułów)"""
        self.mode_var.set(mode)
        self.in_text.delete('1.0', 'end')
        self.in_text.insert('1.0', text)
        self._send()