#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Auto-wydzielone z ui/main_window.py (FIX39)."""

from core.safe import swallow
from tkinter import messagebox
import re
import os
from datetime import datetime

from core.config import Config
from core.logger import logger
# FIX33: importy brakujące po podziale monolitu (NameError w runtime)
from core.utils import _safe_open_path


class LogsMixin:
    """Logi budowania: katalog logów, zapis, otwieranie folderu."""

    # ===================== LOG MANAGEMENT =====================

    def _get_logs_dir(self) -> str:
        """Zwraca ścieżkę do folderu logów"""
        try:
            return str(Config.LOG_DIR)
        except Exception:
            base = os.path.join(os.path.expanduser("~"), ".arduino_editor")
            return os.path.join(base, "logs")

    def _ensure_logs_dir(self) -> str:
        """Tworzy folder logów jeśli nie istnieje"""
        d = self._get_logs_dir()
        try:
            os.makedirs(d, exist_ok=True)
            logger.info(f"Folder logów: {d}")
        except Exception as e:
            logger.error(f"Nie udało się utworzyć folderu logów: {e}")
        return d

    def _write_text_file_safe(self, path: str, text: str) -> bool:
        """Bezpieczny zapis pliku tekstowego"""
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", errors="ignore", newline="\n") as f:
                f.write(text or "")
            logger.info(f"Zapisano plik: {path}")
            return True
        except Exception as e:
            logger.error(f"Błąd zapisu pliku {path}: {e}")
            return False

    def _write_build_log(self, kind: str, text: str) -> str:
        """Zapisuje log build/upload z timestampem"""
        d = self._ensure_logs_dir()
        ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        name = f"{ts}_{kind}.log"
        path = os.path.join(d, name)
        success = self._write_text_file_safe(path, text or "")
       
        if success:
            logger.info(f"Zapisano log {kind} do: {path}")
            self.after(0, lambda: self.set_status(f"💾 Zapisano log: {name}"))
        else:
            logger.error(f"Nie udało się zapisać logu {kind}")
            self.after(0, lambda: self.set_status("❌ Błąd zapisu logu"))
       
        return path if success else ""

    def _save_last_build_log(self):
        """
        Ręczny zapis ostatniego logu kompilacji/uploadu
        """
        try:
            txt = getattr(self, "_last_cli_output_text", "") or ""
            if not txt.strip():
                messagebox.showinfo("Brak logu", "Nie mam jeszcze logu kompilacji.\nNajpierw kliknij Kompiluj lub Upload.")
                return
           
            if "=== ARDUINO CLI UPLOAD ===" in txt:
                kind = "upload_manual"
            else:
                kind = "compile_manual"
           
            path = self._write_build_log(kind, txt)
            if path:
                messagebox.showinfo("Zapisano log",
                                  f"Log został zapisany do:\n{path}\n\n"
                                  f"Możesz go otworzyć w dowolnym edytorze tekstu.")
            else:
                messagebox.showerror("Błąd", "Nie udało się zapisać logu.")
               
        except Exception as e:
            messagebox.showerror("Błąd", f"Wystąpił błąd podczas zapisu logu:\n{e}")

    def _open_logs_folder(self):
        """Otwórz folder z logami w eksploratorze"""
        logs_dir = self._get_logs_dir()
        if os.path.exists(logs_dir):
            _safe_open_path(logs_dir)
        else:
            messagebox.showinfo("Brak folderu", f"Folder logów nie istnieje:\n{logs_dir}")
            
            
    def _simplify_build_log(self, log: str) -> str:
        """
        Upraszcza log kompilacji:
        - Usuwa ścieżki bezwzględne
        - Usuwa sekwencje ANSI
        - Wyciąga najważniejsze błędy
        """
        import re
    
        # Usuń ANSI
        log = re.sub(r'\x1B\[[0-?]*[ -/]*[@-~]', '', log)
    
        # Usuń bezwzględne ścieżki (zachowaj tylko nazwy plików)
        log = re.sub(r'[A-Za-z]:\\(?:[^\\]+\\)+', '', log)
        log = re.sub(r'/(?:[^/]+/)+', '', log)
    
        # Wyciągnij tylko fragment z błędami
        lines = log.split('\n')
        error_lines = []
        error_found = False
        context_before = 5
        context_after = 10
    
        for i, line in enumerate(lines):
            if 'error:' in line.lower():
                start = max(0, i - context_before)
                if not error_found:
                    error_lines.append("\n--- BŁĘDY KOMPILACJI ---\n")
                    error_found = True
            
                for j in range(start, min(len(lines), i + context_after + 1)):
                    if j >= len(error_lines) or error_lines[-1] != lines[j]:
                        error_lines.append(lines[j])
    
        if error_lines:
            return '\n'.join(error_lines)
        else:
            return '\n'.join(lines[-50:])       

    # ===================== AI helpers =====================
   
    def strip_ansi(self, text: str) -> str:
        """Usuwa sekwencje ANSI (kolory) z outputu Arduino CLI."""
        try:

            ansi_re = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")
            return ansi_re.sub("", text or "")
        except Exception:
            return text or ""


    def _get_last_cli_output(self) -> str:
        """Zwraca ostatni zebrany log z arduino-cli"""
        try:
            txt = getattr(self, "_last_cli_output_text", "") or ""
            if txt.strip():
                return txt.strip()

            if hasattr(self, "cli") and hasattr(self.cli, "last_output"):
                return (self.cli.last_output or "").strip()
        except Exception:
            swallow('main_window')
        return ""
