#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.panels.local_ai_panel."""

import tkinter as tk
from tkinter.scrolledtext import ScrolledText
import threading
import queue
from typing import Dict, Optional

class LocalAIPanel(tk.Frame):
   
    def __init__(self, parent, theme: Dict[str, str],
                 model: str = "llama3",
                 endpoint: str = "http://127.0.0.1:11434/api/generate",
                 settings=None):
        super().__init__(parent, bg=theme['bg'])
        self.theme = theme
        self.settings = settings
        if settings is not None:
            # te same wartości, których używa AI Chat (FIX38)
            from core.ai.engine import resolve_local
            cfg = resolve_local(settings)
            model = cfg.model
            endpoint = cfg.url.rstrip("/") + "/api/generate" if cfg.mode == "ollama" else cfg.url
        self.model = model
        self.endpoint = endpoint

        self._q = queue.Queue()
        self._worker = None
        self._stop = threading.Event()

        self.get_selection_cb = None
        self.get_file_cb = None
        self.get_file_path_cb = None

        self._build()
        self.after(120, self._poll_queue)

    def _build(self) -> None:
        top = tk.Frame(self, bg=self.theme['bg'])
        top.pack(fill='x', padx=8, pady=6)

        tk.Label(top, text="🤖 AI (lokalne) – Ollama",
                 bg=self.theme['bg'], fg=self.theme['fg'],
                 font=('Segoe UI', 10, 'bold')).pack(side='left')

        tk.Label(top, text="Model:", bg=self.theme['bg'], fg=self.theme['fg']).pack(side='left', padx=(12, 4))
        self.model_var = tk.StringVar(value=self.model)
        self.model_entry = tk.Entry(top, textvariable=self.model_var, width=12,
                                    bg=self.theme['bg2'], fg=self.theme['fg'], insertbackground=self.theme['fg'])
        self.model_entry.pack(side='left')

        tk.Label(top, text="URL:", bg=self.theme['bg'], fg=self.theme['fg']).pack(side='left', padx=(12, 4))
        self.url_var = tk.StringVar(value=self.endpoint)
        self.url_entry = tk.Entry(top, textvariable=self.url_var, width=34,
                                  bg=self.theme['bg2'], fg=self.theme['fg'], insertbackground=self.theme['fg'])
        self.url_entry.pack(side='left', padx=(0, 8))

        self.status_var = tk.StringVar(value="Gotowe")
        tk.Label(top, textvariable=self.status_var, bg=self.theme['bg'], fg=self.theme['fg']).pack(side='right')

        mid = tk.Frame(self, bg=self.theme['bg'])
        mid.pack(fill='both', expand=True, padx=8, pady=(0, 8))

        self.out = ScrolledText(mid, height=18, wrap='word',
                                bg=self.theme.get('read_bg', self.theme.get('edit_bg', '#1b1b1b')),
                                fg=self.theme.get('fg', '#d4d4d4'),
                                insertbackground=self.theme['fg'])
        self.out.pack(fill='both', expand=True)
        self.out.insert('end', "➡️ Uruchom w tle:  ollama serve  (oraz np. wcześniej: ollama pull llama3)\n\n")
        self.out.config(state='disabled')

        bottom = tk.Frame(self, bg=self.theme['bg'])
        bottom.pack(fill='x', padx=8, pady=(0, 10))

        self.prompt = tk.Entry(bottom, bg=self.theme.get('edit_bg', '#252526'), fg=self.theme.get('fg', '#d4d4d4'),
                               insertbackground=self.theme['fg'])
        self.prompt.pack(side='left', fill='x', expand=True)

        self.btn_send = tk.Button(bottom, text="Wyślij", command=self.ask_text,
                                  bg=self.theme['accent'], fg='white', relief='flat')
        self.btn_send.pack(side='left', padx=(8, 0))

        self.btn_sel = tk.Button(bottom, text="Wyślij zaznaczenie", command=self.ask_selection,
                                 bg=self.theme['bg2'], fg=self.theme['fg'], relief='flat')
        self.btn_sel.pack(side='left', padx=(8, 0))

        self.btn_file = tk.Button(bottom, text="Wyślij cały plik", command=self.ask_file,
                                  bg=self.theme['bg2'], fg=self.theme['fg'], relief='flat')
        self.btn_file.pack(side='left', padx=(8, 0))

        self.prompt.bind('<Return>', lambda e: self.ask_text())

    def _append(self, s: str) -> None:
        self.out.config(state='normal')
        self.out.insert('end', s)
        self.out.see('end')
        self.out.config(state='disabled')

    def _set_status(self, s: str) -> None:
        self.status_var.set(s)

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self._q.get_nowait()
                if kind == "status":
                    self._set_status(payload)
                elif kind == "text":
                    self._append(payload)
        except queue.Empty:
            pass
        self.after(120, self._poll_queue)

    def ask_text(self) -> None:
        q = (self.prompt.get() or "").strip()
        if not q:
            return
        self.prompt.delete(0, 'end')
        self._append(f"\n🟦 Ty: {q}\n")
        self._start_request(self._build_prompt(q, extra=None))

    def ask_selection(self) -> None:
        if not self.get_selection_cb:
            self._append("\n⚠️ Brak podpiętej funkcji pobrania zaznaczenia.\n")
            return
        sel = (self.get_selection_cb() or "").strip()
        if not sel:
            self._append("\n⚠️ Nie ma zaznaczenia w edytorze.\n")
            return
        q = (self.prompt.get() or "").strip()
        self.prompt.delete(0, 'end')
        self._append(f"\n🟦 Ty: {q or '(pytanie do zaznaczenia)'}\n")
        self._start_request(self._build_prompt(q or "Wyjaśnij i popraw ten fragment:", extra=sel))

    def ask_file(self) -> None:
        if not self.get_file_cb:
            self._append("\n⚠️ Brak podpiętej funkcji pobrania pliku.\n")
            return
        content = (self.get_file_cb() or "").strip()
        if not content:
            self._append("\n⚠️ Bieżący plik jest pusty.\n")
            return
        q = (self.prompt.get() or "").strip()
        self.prompt.delete(0, 'end')
        path = ""
        if self.get_file_path_cb:
            path = self.get_file_path_cb() or ""
        header = f"Plik: {path}\n" if path else ""
        self._append(f"\n🟦 Ty: {q or '(pytanie do pliku)'}\n")
        self._start_request(self._build_prompt(q or "Przeanalizuj i zasugeruj poprawki:", extra=header + content))

    def _build_prompt(self, user_q: str, extra: Optional[str]) -> str:
        base = (
            "Jesteś asystentem programowania Arduino/ESP32. "
            "Odpowiadaj konkretnie, podawaj poprawki kodu i krótkie uzasadnienie. "
            "Jeśli widzisz błąd kompilacji, podaj minimalny patch.\n\n"
        )
        if extra:
            base += "=== KONTEKST / KOD ===\n" + extra + "\n\n"
        base += "=== PYTANIE ===\n" + user_q + "\n"
        return base

    def _start_request(self, prompt: str) -> None:
        if self._worker and self._worker.is_alive():
            self._append("\n⏳ AI jeszcze pracuje – poczekaj na odpowiedź.\n")
            return

        model = (self.model_var.get() or "llama3").strip()
        url = (self.url_var.get() or "http://127.0.0.1:11434/api/generate").strip()
        self._worker = threading.Thread(target=self._worker_run, args=(url, model, prompt), daemon=True)
        self._worker.start()

    def _worker_run(self, url: str, model: str, prompt: str) -> None:
        self._q.put(("status", "Łączenie..."))
        try:
            from core.ai.ai_router import AIRouter
            # adres/model z pól panelu; tryb wykrywany z adresu
            router = AIRouter(self.settings if self.settings is not None else {},
                              overrides={"local_ai_url": url, "local_ai_model": model,
                                         "local_ai_mode": ""})
            res = router.send(prompt, provider="LOCAL")
            if res.ok:
                self._q.put(("text", f"🟩 AI: {res.text}\n"))
                self._q.put(("status", "Gotowe"))
                if self.settings is not None:
                    from core.ai.engine import store_local_choice
                    store_local_choice(self.settings, url, model)
            else:
                self._q.put(("text", f"🟥 Błąd AI: {res.error}\n"))
                self._q.put(("status", "Błąd"))
        except Exception as e:
            self._q.put(("text", f"🟥 Błąd AI: {e}\n"))
            self._q.put(("status", "Błąd"))


# ============================================================================
# OPENAI PANEL (bez zmian)
# ============================================================================

