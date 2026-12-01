#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Auto-wydzielone z ui/main_window.py (FIX39)."""

from core.safe import swallow
import tkinter as tk

from core.logger import logger
# FIX33: importy brakujące po podziale monolitu (NameError w runtime)


class AIMixin:
    """Integracja z AI: kontekst dla czatu, wysyłka logu po błędzie."""

    def _ai_get_selection(self) -> str:
        """Zwróć zaznaczony tekst z aktywnej zakładki"""
        try:
            w = self._get_active_text()
            if not w:
                return ""
            return w.get("sel.first", "sel.last")
        except tk.TclError:
            return ""
        except Exception:
            return ""


    def _ai_get_file(self) -> str:
        """Zwróć cały tekst aktualnej zakładki"""
        try:
            return self.editor.get_active_content()
        except Exception:
            return ""

    def _ai_get_file_path(self) -> str:
        try:
            path = self.editor.get_active_path()
            if path:
                return str(path)
        except Exception:
            swallow('main_window')
        return ""

    def _auto_send_compile_log_to_ai(self, kind="compile_failed"):
        """
        Automatycznie wysyła log kompilacji do AI.
        Wywoływane po nieudanej kompilacji lub uploadzie.
        """
        try:
            # Pobierz ostatni log
            log_text = getattr(self, "_last_cli_output_text", "")
            if not log_text:
                logger.warning("Brak logu do wysłania do AI")
                return
        
            # Użyj uproszczonego logu z błędami
           # simplified_log = self._simplify_build_log(log_text)
            simplified_log = log_text  # Wyślij CAŁY log
        
            # Przełącz na zakładkę AI Online
            for i in range(self.notebook.index('end')):
                tab_text = self.notebook.tab(i, "text")
                if "🤖 AI (Online)" in tab_text:
                    self.notebook.select(i)
                    break
        
            # Wyślij do panelu AI
            if hasattr(self, 'openai_panel'):
                # Wyczyść poprzednią zawartość
                self.openai_panel.in_text.delete('1.0', 'end')
                # Wklej log
                self.openai_panel.in_text.insert('1.0', simplified_log)
                # Ustaw odpowiedni tryb
                if hasattr(self.openai_panel, 'mode_var'):
                    self.openai_panel.mode_var.set("Analiza kompilacji / błędów")
            
                logger.info(f"Wysłano log do AI asystenta (kind={kind})")
            
                # Opcjonalnie automatycznie wyślij
                # self.openai_panel._send()
            else:
                logger.warning("Brak panelu AI Online")
            
        except Exception as e:
            logger.error(f"Błąd w _auto_send_compile_log_to_ai: {e}")
