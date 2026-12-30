#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI Chat Tab (Build & Code Assistant)
===================================

To jest NOWA wersja zakładki AI (zastępuje stary "Asystent kompilacji").

Założenia:
- To jest normalne okno rozmowy (chat) z AI.
- Może działać jako:
  - analiza błędów kompilacji (wklej log)
  - pomoc w kodzie (dołącz zaznaczenie / cały plik)
- Ma wybór providera AI.
- Domyślnie: ONLINE; LOCAL uaktywnia się po wykryciu Ollama.

Ważne:
- Ten panel nie może się "wysypać" i zostawić pustego UI.
- Nie wolno połykać wyjątków podczas budowania layoutu.
"""

from core.safe import swallow
import tkinter as tk

from core.ai.ai_router import AIRouter
from core.ai.chat_memory import ChatMemory
from core.ai.privacy import SAVE_ONLINE_KEY, clip_attachment, ensure_online_consent, history_enabled
from core.ai.ollama_helper import get_ollama_models
from core.ai.engine import get_local_model, set_local_model, resolve_local, ollama_base
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from typing import Dict, Optional, Callable, Any, List, Tuple
import threading
import queue
import traceback



# ============================================================================
# AI PROVIDERS (placeholder)
# ============================================================================
# Na start robimy minimalny router:
# - LOCAL: wywołuje istniejący LocalAIPanel (jeśli jest dostępny) -> przez callback
# - ONLINE: placeholder (w przyszłości OpenAI / DeepSeek / inne)
#
# Docelowo przeniesiemy to do core/ai/ai_router.py
# ale teraz priorytetem jest STABILNE UI.
# ============================================================================


class AIChatTab(tk.Frame):
    """Zakładka rozmowy z AI (stabilna)."""

    def __init__(
        self,
        parent,
        theme: Dict[str, str],
        settings: Any,
        get_last_build_log_cb: Optional[Callable[[], str]] = None,
        get_selection_cb: Optional[Callable[[], str]] = None,
        get_file_cb: Optional[Callable[[], str]] = None,
        get_file_path_cb: Optional[Callable[[], str]] = None,
        local_ai_send_cb: Optional[Callable[[str], str]] = None,
    ):
        super().__init__(parent, bg=theme.get("bg", "#1e1e1e"))

        self.theme = theme
        self.settings = settings

        # Modele AI. Widoczny combobox jest wspólny dla ONLINE/LOCAL,
        # ale wartości są przełączane razem z providerem.
        self._online_models = [
            "gpt-5.4-mini",
            "gpt-5-mini",
            "gpt-5",
            "gpt-4.1-mini",
            "gpt-4o-mini",
        ]
        self._online_model_var = tk.StringVar(
            value=str(self.settings.get('openai_model', 'gpt-5.4-mini') or 'gpt-5.4-mini')
        )
        self._local_model_var = tk.StringVar(value=get_local_model(self.settings))
        self._model_var = tk.StringVar(value=self._online_model_var.get())
        self._last_local_notice = None


        self.get_last_build_log_cb = get_last_build_log_cb
        self.get_selection_cb = get_selection_cb
        self.get_file_cb = get_file_cb
        self.get_file_path_cb = get_file_path_cb

        # callback do lokalnego AI (na start)
        self.local_ai_send_cb = local_ai_send_cb

        # kolejka odpowiedzi z wątku
        self._q: "queue.Queue[Tuple[str, str]]" = queue.Queue()
        self._worker_running = False

        # ===== Chat Memory =====
        self._chat_memory = ChatMemory(self.settings or {})
        self._messages = self._chat_memory.load("ONLINE")  # provider ustawimy później


        # stan
        self._auto_attach_log = tk.BooleanVar(value=True)
        self._auto_attach_selection = tk.BooleanVar(value=False)
        self._auto_attach_file = tk.BooleanVar(value=False)

        # Provider. ONLINE jest bezpiecznym domyślnym trybem, bo LOCAL
        # wymaga osobno uruchomionej usługi Ollama.
        default_provider = str(self.settings.get("ai_provider", "ONLINE")).upper()
        if default_provider not in ("LOCAL", "ONLINE"):
            default_provider = "ONLINE"
        self._provider = tk.StringVar(value=default_provider)
        self._local_available = False
        self._local_models = []

        self._build_ui()
        self.after(120, self._poll_queue)

    # ---------------------------------------------------------------------
    # UI
    # ---------------------------------------------------------------------

    def _build_ui(self) -> None:
        # ===== TOP BAR =====
        top = tk.Frame(self, bg=self.theme.get("bg2", self.theme.get("bg", "#1e1e1e")))
        top.pack(fill="x", padx=8, pady=8)

        title = tk.Label(
            top,
            text="🤖 AI Chat (Build & Code Assistant)",
            bg=top["bg"],
            fg=self.theme.get("fg", "#d4d4d4"),
            font=("Segoe UI", 11, "bold"),
        )
        title.pack(side="left")

        # Provider
        tk.Label(
            top,
            text="AI:",
            bg=top["bg"],
            fg=self.theme.get("fg", "#d4d4d4"),
        ).pack(side="left", padx=(14, 4))

        self._provider_combo = ttk.Combobox(
            top,
            values=["ONLINE", "LOCAL"],
            textvariable=self._provider,
            state="readonly",
            width=10,
        )
        self._provider_combo.pack(side="left")
        self._provider_combo.bind("<<ComboboxSelected>>", lambda e: self._on_provider_change())


        # Wczytaj pamięć dla aktualnego providera
        try:
            self._messages = self._chat_memory.load(self._provider.get())
        except Exception:
            self._messages = []


        # Aktywny model (aktualizowany po odpowiedzi)
        self._model_lbl = tk.Label(
            top,
            text="Model: " + self._model_var.get(),
            bg=top["bg"],
            fg=self.theme.get("fg", "#d4d4d4"),
        )
        self._model_lbl.pack(side="left", padx=(10, 0))
        # LOCAL model (lista z Ollama)
        self._local_model_combo = ttk.Combobox(
            top,
            textvariable=self._model_var,
            state="readonly",
            width=22,
            values=[]
        )
        self._local_model_combo.pack(side="left", padx=(12, 2))
        self._local_model_combo.bind("<<ComboboxSelected>>", lambda e: self._apply_selected_model())

        self._local_refresh_btn = tk.Button(
            top,
            text="↻",
            command=self.refresh_local_models,
            bg=self.theme.get("btn_bg", "#404040"),
            fg=self.theme.get("fg", "#d4d4d4"),
            relief="flat",
            width=2,
        )
        self._local_refresh_btn.pack(side="left", padx=(0, 8))


        # Attach options (checkboxy)
        attach = tk.Frame(top, bg=top["bg"])
        attach.pack(side="right")

        tk.Checkbutton(
            attach,
            text="Dołącz log",
            variable=self._auto_attach_log,
            bg=top["bg"],
            fg=self.theme.get("fg", "#d4d4d4"),
            selectcolor=self.theme.get("bg", "#1e1e1e"),
            activebackground=top["bg"],
            activeforeground=self.theme.get("fg", "#d4d4d4"),
        ).pack(side="left", padx=4)

        tk.Checkbutton(
            attach,
            text="Zaznaczenie",
            variable=self._auto_attach_selection,
            bg=top["bg"],
            fg=self.theme.get("fg", "#d4d4d4"),
            selectcolor=self.theme.get("bg", "#1e1e1e"),
            activebackground=top["bg"],
            activeforeground=self.theme.get("fg", "#d4d4d4"),
        ).pack(side="left", padx=4)

        tk.Checkbutton(
            attach,
            text="Plik",
            variable=self._auto_attach_file,
            bg=top["bg"],
            fg=self.theme.get("fg", "#d4d4d4"),
            selectcolor=self.theme.get("bg", "#1e1e1e"),
            activebackground=top["bg"],
            activeforeground=self.theme.get("fg", "#d4d4d4"),
        ).pack(side="left", padx=4)

        # ===== INPUT (GÓRA) =====
        input_wrap = tk.Frame(self, bg=self.theme.get("bg", "#1e1e1e"))
        input_wrap.pack(fill="x", padx=8, pady=(0, 8))

        # Toolbar nad inputem
        bar = tk.Frame(input_wrap, bg=input_wrap["bg"])
        bar.pack(fill="x", pady=(0, 6))

        tk.Button(
            bar,
            text="📌 Wklej log",
            command=self.paste_last_log,
            bg=self.theme.get("btn_bg", "#404040"),
            fg=self.theme.get("fg", "#d4d4d4"),
            relief="flat",
        ).pack(side="left", padx=2)

        tk.Button(
            bar,
            text="📎 Wklej kod",
            command=self.paste_code,
            bg=self.theme.get("btn_bg", "#404040"),
            fg=self.theme.get("fg", "#d4d4d4"),
            relief="flat",
        ).pack(side="left", padx=2)

        tk.Button(
            bar,
            text="🧹 Wyczyść",
            command=self.clear_chat,
            bg=self.theme.get("btn_bg", "#404040"),
            fg=self.theme.get("fg", "#d4d4d4"),
            relief="flat",
        ).pack(side="left", padx=2)

        tk.Button(
            bar,
            text="🔄 Nowy wątek",
            command=self.reset_context,
            bg=self.theme.get("btn_bg", "#404040"),
            fg=self.theme.get("fg", "#d4d4d4"),
            relief="flat",
        ).pack(side="left", padx=2)

        self._save_online_var = tk.BooleanVar(value=history_enabled(self.settings, "ONLINE"))
        tk.Checkbutton(
            bar,
            text="Zapisuj rozmowy ONLINE na dysku",
            variable=self._save_online_var,
            command=self._on_toggle_save_online,
            bg=self.theme.get("bg2", self.theme.get("bg", "#1e1e1e")),
            fg=self.theme.get("fg", "#d4d4d4"),
            selectcolor=self.theme.get("btn_bg", "#404040"),
            activebackground=self.theme.get("bg2", self.theme.get("bg", "#1e1e1e")),
            activeforeground=self.theme.get("fg", "#d4d4d4"),
            relief="flat",
        ).pack(side="left", padx=8)

        
        tk.Button(
            bar,
            text="➡️ Wyślij (Ctrl+Enter)",
            command=self.send_message,
            bg=self.theme.get("accent", "#007acc"),
            fg="white",
            relief="flat",
        ).pack(side="right", padx=2)

        self.input = ScrolledText(
            input_wrap,
            height=5,
            wrap=tk.WORD,
            bg=self.theme.get("edit_bg", "#252526"),
            fg=self.theme.get("fg", "#d4d4d4"),
            insertbackground=self.theme.get("fg", "#d4d4d4"),
            font=("Consolas", 10),
            relief="flat",
        )
        self.input.pack(fill="x")

        # skróty
        self.input.bind("<Control-Return>", lambda e: self.send_message())

        # ===== CHAT HISTORY (DÓŁ) =====
        mid = tk.Frame(self, bg=self.theme.get("bg", "#1e1e1e"))
        mid.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self.chat = ScrolledText(
            mid,
            wrap=tk.WORD,
            bg=self.theme.get("edit_bg", "#252526"),
            fg=self.theme.get("fg", "#d4d4d4"),
            insertbackground=self.theme.get("fg", "#d4d4d4"),
            font=("Consolas", 10),
            relief="flat",
        )
        self.chat.pack(fill="both", expand=True)
        self.chat.config(state="disabled")

        # tags
        self.chat.tag_configure("user", foreground=self.theme.get("accent", "#4fc3f7"))
        self.chat.tag_configure("ai", foreground=self.theme.get("ok", "#8bc34a"))
        self.chat.tag_configure("sys", foreground=self.theme.get("warn", "#ffb74d"))
        self.chat.tag_configure("err", foreground=self.theme.get("error", "#ff6b6b"))

                # Odtwórz rozmowę z pamięci
        self._rebuild_chat_from_memory()
        self._sync_model_ui_for_provider()

                # Spróbuj wykryć modele LOCAL (Ollama)
        self.refresh_local_models(announce=False)

        self._append_sys(
            "Gotowe. To jest stabilna zakładka rozmowy z AI.\n\n"
            "Wybierz provider (ONLINE/LOCAL) i kliknij Wyślij.\n"
        )


    # ---------------------------------------------------------------------
    # Helpers
    # ---------------------------------------------------------------------

    def _append(self, text: str, tag: str) -> None:
        self.chat.config(state="normal")
        self.chat.insert("end", text, tag)
        self.chat.see("end")
        self.chat.config(state="disabled")

    def _append_user(self, text: str) -> None:
        self._append(f"\n🧑 Ty:\n{text.strip()}\n", "user")

    def _append_ai(self, text: str) -> None:
        try:
            first = (text or "").strip().splitlines()[0].strip()
            if first.startswith("[") and "/" in first and first.endswith("]"):
                # np. [ONLINE/gpt-5.4-mini]
                self._model_lbl.config(text="Model: " + first.strip("[]"))
        except Exception:
            swallow('ai_build_assistant')
        self._append(f"\n🤖 AI:\n{text.strip()}\n", "ai")

    def _append_sys(self, text: str) -> None:
        self._append(f"\nℹ️ {text.strip()}\n", "sys")

    def _append_err(self, text: str) -> None:
        self._append(f"\n❌ {text.strip()}\n", "err")

    # ---------------------------------------------------------------------
    # Public API for BuildPanel
    # ---------------------------------------------------------------------

    def on_build_failed(self, build_log: str) -> None:
        """Wywoływane przez BuildPanel po nieudanej kompilacji."""
        if not build_log or not build_log.strip():
            return

        self._append_sys("Wykryto błąd kompilacji – log został dołączony do czatu.")
        self._append(f"\n===== BUILD LOG =====\n{build_log.strip()}\n=====================\n", "sys")

    
    def _sync_model_ui_for_provider(self) -> None:
        """Synchronizuje widoczny model i listę modeli z aktualnym providerem."""
        prov = (self._provider.get() or "ONLINE").upper()
        if prov == "ONLINE":
            model = str(self.settings.get("openai_model", "gpt-5.4-mini") or "gpt-5.4-mini")
            if model not in self._online_models:
                self._online_models.insert(0, model)
            self._online_model_var.set(model)
            self._model_var.set(model)
            try:
                self._local_model_combo.configure(state="readonly", values=self._online_models)
            except Exception:
                swallow('ai_build_assistant')
            try:
                self._local_refresh_btn.configure(state="disabled")
            except Exception:
                swallow('ai_build_assistant')
            try:
                self._model_lbl.config(text=f"Model: {model}")
            except Exception:
                swallow('ai_build_assistant')
        else:
            model = get_local_model(self.settings)
            self._local_model_var.set(model)
            self._model_var.set(model)
            try:
                self._local_refresh_btn.configure(state="normal")
            except Exception:
                swallow('ai_build_assistant')
            if not self._local_available:
                try:
                    self._local_model_combo.configure(state="disabled", values=[])
                except Exception:
                    swallow('ai_build_assistant')
            else:
                try:
                    self._local_model_combo.configure(state="readonly", values=self._local_models)
                except Exception:
                    swallow('ai_build_assistant')
            try:
                self._model_lbl.config(text=f"Model: {model or '(brak modelu LOCAL)'}")
            except Exception:
                swallow('ai_build_assistant')

    def _apply_selected_model(self) -> None:
        """Zapisuje model do właściwego ustawienia zależnie od providera."""
        prov = (self._provider.get() or "ONLINE").upper()
        model = (self._model_var.get() or "").strip()
        if not model:
            return
        key = "openai_model" if prov == "ONLINE" else None
        if key is None:
            set_local_model(self.settings, model)
            try:
                self.settings.save()
            except Exception:
                swallow('ai_build_assistant')
            return
        try:
            if hasattr(self.settings, "set"):
                self.settings.set(key, model)
                try:
                    self.settings.save()
                except Exception:
                    swallow('ai_build_assistant')
            elif isinstance(self.settings, dict):
                self.settings[key] = model
        except Exception:
            swallow('ai_build_assistant')
        if prov == "ONLINE":
            self._online_model_var.set(model)
        else:
            self._local_model_var.set(model)
        try:
            self._model_lbl.config(text=f"Model: {model}")
        except Exception:
            swallow('ai_build_assistant')

    def _save_provider_setting(self, provider: str) -> None:
        """Zapisuje provider bez założenia konkretnej implementacji SettingsManager."""
        try:
            if hasattr(self.settings, "set"):
                self.settings.set("ai_provider", provider)
                try:
                    self.settings.save()
                except Exception:
                    swallow('ai_build_assistant')
            elif isinstance(self.settings, dict):
                self.settings["ai_provider"] = provider
        except Exception:
            swallow('ai_build_assistant')

    def _switch_to_online_no_ollama(self, announce: bool = True) -> None:
        """Przełącza AI Chat na ONLINE, gdy lokalny serwer Ollama nie jest dostępny."""
        self._local_available = False
        try:
            self._local_model_combo.configure(state="disabled", values=[])
        except Exception:
            swallow('ai_build_assistant')

        if (self._provider.get() or "").upper() != "ONLINE":
            self._provider.set("ONLINE")
            self._save_provider_setting("ONLINE")
            try:
                self._messages = self._chat_memory.load("ONLINE")
                self._rebuild_chat_from_memory()
            except Exception:
                swallow('ai_build_assistant')
            self._sync_model_ui_for_provider()
            if announce:
                self._append_sys(
                    "Ollama niewykryta lub nieuruchomiona — przełączono AI Chat na ONLINE. "
                    "LOCAL będzie dostępny po uruchomieniu Ollama."
                )
        elif announce:
            self._sync_model_ui_for_provider()
            self._append_sys(
                "LOCAL niedostępny: Ollama nie została wykryta lub nie jest uruchomiona. "
                "AI Chat pozostaje w trybie ONLINE."
            )

    def _on_provider_change(self) -> None:
        """Zmiana providera = osobna pamięć rozmowy; LOCAL wymaga działającej Ollama."""
        try:
            prov = (self._provider.get() or "ONLINE").upper()

            if prov == "LOCAL" and not self._local_available:
                # Ponowny szybki probe daje szansę po uruchomieniu Ollama w trakcie pracy.
                self.refresh_local_models(announce=False)
                if not self._local_available:
                    self._switch_to_online_no_ollama(announce=True)
                    return

            self._save_provider_setting(prov)
            self._messages = self._chat_memory.load(prov)
            self._rebuild_chat_from_memory()
            self._sync_model_ui_for_provider()
            self._append_sys(f"Przełączono AI na: {prov} (wczytano historię).")
        except Exception:
            swallow('ai_build_assistant')

    def _rebuild_chat_from_memory(self) -> None:
        """
        Czyści okno i odtwarza rozmowę z pamięci.
        """
        try:
            self.chat.config(state="normal")
            self.chat.delete("1.0", "end")
            self.chat.config(state="disabled")

            for m in (self._messages or []):
                role = (m.get("role") or "").lower()
                content = str(m.get("content") or "").strip()
                if not content:
                    continue
                if role == "user":
                    self._append_user(content)
                elif role == "assistant":
                    self._append_ai(content)
                else:
                    # system
                    self._append_sys(content)
        except Exception:
            swallow('ai_build_assistant')


    def reset_context(self) -> None:
        """
        Resetuje TYLKO kontekst wysyłany do AI (self._messages),
        ale NIE czyści okna czatu.

        Użycie:
        - gdy zaczynasz nowy temat
        - gdy rozmowa jest długa i AI zaczyna mieszać
        """
        try:
            prov = (self._provider.get() or "ONLINE").upper()
        except Exception:
            prov = "ONLINE"

        try:
            self._messages = []
            self._chat_memory.save(prov, self._messages)
        except Exception:
            swallow('ai_build_assistant')

        self._append_sys("🔄 Nowy wątek: kontekst AI został zresetowany (okno rozmowy bez zmian).")


    def refresh_local_models(self, announce: bool = True) -> None:
        """
        Pobiera listę modeli z Ollama i uzupełnia combobox.

        Brak odpowiedzi z Ollama nie jest błędem aplikacji. W takim przypadku
        LOCAL jest oznaczany jako niedostępny, a AI Chat korzysta z ONLINE.
        """
        try:
            models = get_ollama_models(ollama_base(resolve_local(self.settings).url))

            if not models:
                self._local_available = False
                self._local_models = []
                if (self._provider.get() or "").upper() == "LOCAL":
                    try:
                        self._local_model_combo.configure(state="disabled", values=[])
                    except Exception:
                        swallow('ai_build_assistant')
                    self._switch_to_online_no_ollama(announce=announce)
                else:
                    # ONLINE ma własną listę modeli i brak Ollamy nie może jej wyczyścić.
                    self._sync_model_ui_for_provider()
                    if announce:
                        self._append_sys(
                            "LOCAL niedostępny: Ollama nie została wykryta lub nie jest uruchomiona. "
                            "AI Chat pozostaje w trybie ONLINE."
                        )
                return

            self._local_available = True
            self._local_models = list(models)
            cur = (self._local_model_var.get() or "").strip()
            if cur not in models:
                self._local_model_var.set(models[0])
                try:
                    if hasattr(self.settings, "set"):
                        set_local_model(self.settings, models[0])
                    elif isinstance(self.settings, dict):
                        set_local_model(self.settings, models[0])
                except Exception:
                    swallow('ai_build_assistant')

            if (self._provider.get() or "ONLINE").upper() == "LOCAL":
                self._model_var.set(self._local_model_var.get())
                self._local_model_combo.configure(state="readonly", values=models)
                self._local_refresh_btn.configure(state="normal")
                self._model_lbl.config(text=f"Model: {self._model_var.get()}")

            if announce:
                self._append_sys(f"LOCAL: wykryto {len(models)} modeli Ollama.")
        except Exception as e:
            self._local_available = False
            self._local_models = []
            if (self._provider.get() or "").upper() == "LOCAL":
                try:
                    self._local_model_combo.configure(state="disabled", values=[])
                except Exception:
                    swallow('ai_build_assistant')
                self._switch_to_online_no_ollama(announce=announce)
            else:
                self._sync_model_ui_for_provider()
                if announce:
                    self._append_sys(f"LOCAL niedostępny (Ollama): {e}")

    def _apply_local_model(self) -> None:
        """
        Zapisuje wybrany model LOCAL do settings (klucz zgodny z resolve_local).
        """
        try:
            m = (self._model_var.get() or self._local_model_var.get() or "").strip()
            if not m:
                return
            set_local_model(self.settings, m)
            if hasattr(self.settings, "save"):
                try:
                    self.settings.save()
                except Exception:
                    swallow('ai_build_assistant')
            self._append_sys(f"LOCAL model ustawiony: {m}")
        except Exception:
            swallow('ai_build_assistant')

# ---------------------------------------------------------------------
    # Actions
    # ---------------------------------------------------------------------

    def paste_last_log(self) -> None:
        try:
            if not self.get_last_build_log_cb:
                self._append_err("Brak callbacku get_last_build_log_cb().")
                return
            txt = self.get_last_build_log_cb() or ""
            if not txt.strip():
                self._append_sys("Brak logu kompilacji. Najpierw kliknij Kompiluj/Upload.")
                return
            self.input.insert("end", "\n\n===== BUILD LOG =====\n" + txt.strip() + "\n=====================\n")
        except Exception as e:
            self._append_err(f"Nie udało się wkleić logu: {e}")

    def paste_code(self) -> None:
        parts: List[str] = []
        try:
            if self._auto_attach_selection.get() and self.get_selection_cb:
                sel = self.get_selection_cb() or ""
                if sel.strip():
                    parts.append("===== SELECTION =====\n" + sel.strip() + "\n=====================")
            if self._auto_attach_file.get() and self.get_file_cb:
                code = self.get_file_cb() or ""
                if code.strip():
                    parts.append("===== FILE =====\n" + code.strip() + "\n===============")
            if not parts:
                # fallback: selection first
                if self.get_selection_cb:
                    sel = self.get_selection_cb() or ""
                    if sel.strip():
                        parts.append("===== SELECTION =====\n" + sel.strip() + "\n=====================")
                if not parts and self.get_file_cb:
                    code = self.get_file_cb() or ""
                    if code.strip():
                        parts.append("===== FILE =====\n" + code.strip() + "\n===============")

            if not parts:
                self._append_sys("Nie mam kodu do wklejenia (brak zaznaczenia i brak pliku).")
                return

            self.input.insert("end", "\n\n" + "\n\n".join(parts) + "\n")
        except Exception as e:
            self._append_err(f"Nie udało się wkleić kodu: {e}")

    def _on_toggle_save_online(self) -> None:
        """Włącza/wyłącza zapis rozmów ONLINE na dysku; po wyłączeniu kasuje istniejący plik."""
        on = bool(self._save_online_var.get())
        try:
            self.settings.set(SAVE_ONLINE_KEY, on)
            if hasattr(self.settings, "save"):
                self.settings.save()
        except Exception:
            swallow('ai_build_assistant')
        if not on:
            self._chat_memory.purge("ONLINE")
            self._append_sys("Zapis rozmów ONLINE wyłączony – zapisaną historię usunięto z dysku.")
        else:
            self._append_sys("Rozmowy ONLINE będą zapisywane w ~/.arduino_editor/ai_chat (jawnym tekstem).")

    def clear_chat(self) -> None:
        self.chat.config(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.config(state="disabled")
        self._messages = []
        try:
            self._chat_memory.clear(self._provider.get())
        except Exception:
            swallow('ai_build_assistant')
        self._append_sys("Wyczyszczono rozmowę.")

    def send_message(self) -> None:
        if (self._provider.get() or "ONLINE").upper() == "LOCAL" and not self._local_available:
            self._switch_to_online_no_ollama(announce=True)
        self._apply_selected_model()

        prompt = (self.input.get("1.0", "end") or "").strip()
        if not prompt:
            return

        # FIX42: zgoda na wysyłanie kodu do zewnętrznego API (pytamy raz)
        if (self._provider.get() or "ONLINE").upper() == "ONLINE" and not ensure_online_consent(self.settings):
            self._append_sys("Anulowano – nic nie wysłano do OpenAI. Wybierz LOCAL, aby pracować bez wysyłania kodu.")
            return

        # build full prompt
        full = prompt

        if self._auto_attach_log.get() and self.get_last_build_log_cb:
            try:
                log = self.get_last_build_log_cb() or ""
                if log.strip():
                    full += "\n\n===== BUILD LOG =====\n" + clip_attachment(log.strip()) + "\n=====================\n"
            except Exception:
                swallow('ai_build_assistant')

        if self._auto_attach_selection.get() and self.get_selection_cb:
            try:
                sel = self.get_selection_cb() or ""
                if sel.strip():
                    full += "\n\n===== SELECTION =====\n" + clip_attachment(sel.strip()) + "\n=====================\n"
            except Exception:
                swallow('ai_build_assistant')

        if self._auto_attach_file.get() and self.get_file_cb:
            try:
                code = self.get_file_cb() or ""
                if code.strip():
                    full += "\n\n===== FILE =====\n" + clip_attachment(code.strip()) + "\n=====================\n"
            except Exception:
                swallow('ai_build_assistant')

        self.input.delete("1.0", "end")
        self._append_user(prompt)

        # pamięć
        try:
            self._messages.append({"role": "user", "content": prompt})
            self._chat_memory.save(self._provider.get(), self._messages)
        except Exception:
            swallow('ai_build_assistant')
        self._append_sys(f"Wysyłam do AI... (provider={self._provider.get()})")

        if self._worker_running:
            self._append_sys("AI już pracuje – poczekaj na odpowiedź.")
            return

        self._worker_running = True
        t = threading.Thread(target=self._worker_send, args=(full, self._provider.get()), daemon=True)
        t.start()

    def _worker_send(self, full_prompt: str, provider: str) -> None:
        """
        Worker thread - wysyła prompt do AIRouter i wrzuca wynik do kolejki.
        """
        try:
            provider = (provider or "LOCAL").upper()

            # Router korzysta z settings.json aplikacji
            router = AIRouter(self.settings or {})
            resp = router.send(full_prompt, provider=provider, messages=self._messages)

            if not resp.ok:
                self._q.put(("err", f"{provider}: {resp.error or 'Błąd AI'}"))
                return

            txt = (resp.text or "").strip()
            if not txt:
                txt = "(AI nie zwróciło odpowiedzi)"

            # Dodaj mały nagłówek modelu
            header = f"[{resp.provider}/{resp.model}]"
            try:
                # pamięć rozmowy (ONLINE)
                self._messages.append({"role": "assistant", "content": txt})
                self._chat_memory.save(provider, self._messages)
            except Exception:
                swallow('ai_build_assistant')

            self._q.put(("ai", header + "\n" + txt))

        except Exception as e:
            try:
                tb = traceback.format_exc()
            except Exception:
                tb = ""
            self._q.put(("err", f"Błąd wysyłania do AI: {e}\\n{tb}"))
        finally:
            self._q.put(("sys_done", ""))

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self._q.get_nowait()
                if kind == "ai":
                    self._append_ai(payload)
                elif kind == "err":
                    self._append_err(payload)
                elif kind == "sys_done":
                    self._worker_running = False


                    self._append_sys("Gotowe.")
                else:
                    self._append_sys(payload)
        except queue.Empty:
            pass
        except Exception:
            swallow('ai_build_assistant')
        self.after(120, self._poll_queue)