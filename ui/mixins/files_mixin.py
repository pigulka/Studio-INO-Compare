#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Auto-wydzielone z ui/main_window.py (FIX39)."""

from core.safe import swallow
from tkinter import filedialog, messagebox
import re
import os
from typing import Optional

from core.config import Config
from core.logger import logger
from core.file_io import write_text_file
# FIX33: importy brakujące po podziale monolitu (NameError w runtime)


class FilesMixin:
    """Pliki: nowy/otwórz/zapisz, ostatnie pliki, zapis przed kompilacją."""

    def new_file(self) -> None:
        if self.editor.editor.modified:
            if not messagebox.askyesno("Uwaga", "Niezapisane zmiany. Kontynuować?"):
                return
        self.editor.editor.set_content("")
        self.current_file = None
        self.file_lbl.config(text="Nowy plik")
        self.title("Nowy plik – StudioINOcompare")
        self.refresh()
        logger.info("Utworzono nowy plik")
        self.after(10, self._bind_editor_events)
        self.after(20, self._update_pos)
        self.after(40, self._force_highlight_now)
       

    def open_file(self) -> None:
        if self.editor.editor.modified:
            if not messagebox.askyesno("Uwaga", "Niezapisane zmiany. Kontynuować?"):
                return

        path = filedialog.askopenfilename(
            initialdir=self.settings.get('last_directory', ''),
            filetypes=[
                ("Arduino", "*.ino"),
                ("C++", "*.cpp;*.c"),
                ("Nagłówki", "*.h;*.hpp"),
                ("JSON", "*.json"),
                ("Tekst", "*.txt;*.md"),
                ("Wszystkie", "*.*")
            ]
        )
        if not path:
            return

        try:
            self.current_file = path
            self.project_root = os.path.dirname(path)
            self.after(10, self._bind_editor_events)
            self.after(20, self._update_pos)
            self.after(40, self._force_highlight_now)
            self.current_file = path

            if path.lower().endswith(".ino"):
                self.project_root = os.path.dirname(path)
                self.main_ino = path
                self.project_files.set_folder(self.project_root)

                # FIX30: po wybraniu projektu otwieramy automatycznie TYLKO
                # główny plik .ino. Pozostałe pliki (.h/.hpp/.cpp/.c itd.)
                # pozostają widoczne w panelu projektu po lewej i są
                # otwierane dopiero po kliknięciu przez użytkownika.
                self._open_project_main_ino(self.main_ino)
            else:
                if not getattr(self, "project_root", None):
                    self.project_root = os.path.dirname(path)
                    self.project_files.set_folder(self.project_root)

            self.settings.set('last_directory', os.path.dirname(path))
            self.refresh()
            logger.info(f"Otwarto plik: {path}")

        except Exception as e:
            logger.error(f"Błąd otwierania pliku: {e}")
            messagebox.showerror("Błąd", f"Nie można otworzyć pliku:\n{e}")

    def _open_project_main_ino(self, main_path: str | None = None) -> int:
        """
        FIX30: otwiera automatycznie wyłącznie główny plik projektu .ino.

        Pliki nagłówkowe i źródłowe pozostają widoczne w panelu projektu
        po lewej stronie, ale nie są masowo otwierane jako zakładki.
        To ogranicza koszt tworzenia wielu edytorów, analizy i kolorowania
        składni przy otwieraniu większych projektów.
        """
        if not main_path:
            return 0

        try:
            main_path = os.path.abspath(str(main_path))
        except Exception:
            return 0

        if not os.path.isfile(main_path) or not main_path.lower().endswith(".ino"):
            return 0

        try:
            self.editor.open_file_in_tab(main_path)
            self.current_file = main_path

            try:
                self.notebook.select(0)
            except Exception:
                swallow('main_window')

            logger.info("FIX30: automatycznie otwarto tylko główny plik .ino: %s", main_path)
            return 1
        except Exception as exc:
            logger.warning(f"FIX30: nie udało się otworzyć głównego .ino {main_path}: {exc}")
            return 0

    def open_project_file(self, path: str) -> None:
        """Otwiera plik z folderu projektu"""
        self._open_file_common(path)

    # ===================== SAFE SAVE HELPERS =====================

    def _get_active_editor_content(self) -> str:
        """Zwraca tekst z aktywnego edytora"""
        try:
            return self.editor.get_active_content()
        except Exception:
            try:
                return self.editor.editor.get_content()
            except Exception:
                return ""

    def _get_active_path(self) -> Optional[str]:
        """Zwraca ścieżkę aktywnej zakładki"""
        try:
            return self.editor.get_active_path()
        except Exception:
            return self.current_file

    def _atomic_write(self, path: str, data: str) -> str:
        """
        Zapis atomowy z zachowaniem kodowania, BOM i końców linii pliku
        otwartego w aktywnej zakładce (FIX31). Zwraca użyte kodowanie.
        """
        enc, nl, bom = "utf-8", "\n", False
        try:
            tab = self.editor.get_active_tab()
            if tab is not None and tab.path and os.path.normpath(tab.path) == os.path.normpath(path):
                enc, nl, bom = tab.encoding, tab.newline, tab.bom
        except Exception:
            swallow('main_window')
        used = write_text_file(path, data, encoding=enc, newline=nl, bom=bom)
        if used != enc:
            logger.warning(f"Zapis {path}: znaki spoza {enc} – plik zapisano jako {used}")
            try:
                tab = self.editor.get_active_tab()
                if tab is not None:
                    tab.encoding = used
                    self.editor._update_header()
            except Exception:
                swallow('main_window')
        return used

    def _looks_like_ino(self, data: str) -> bool:
        """Heurystyka: czy treść wygląda jak szkic Arduino (.ino)"""
        s = data
        if re.search(r"\bvoid\s+setup\s*\(", s) and re.search(r"\bvoid\s+loop\s*\(", s):
            return True
        return False

    def _confirm_suspicious_save(self, path: str, data: str) -> bool:
        """Blokada przypadkowego nadpisania .h/.cpp treścią .ino"""
        ext = os.path.splitext(path)[1].lower()

        if ext in (".h", ".hpp", ".cpp", ".cxx", ".cc") and self._looks_like_ino(data):
            return messagebox.askyesno(
                "UWAGA – podejrzany zapis",
                "Wygląda na to, że próbujesz zapisać kod szkicu Arduino (setup/loop)\n"
                f"do pliku: {os.path.basename(path)}\n\n"
                "To może zniszczyć projekt (np. nadpisać .h lub .cpp).\n\n"
                "Czy NA PEWNO zapisać?"
            )

        return True

    def save_file(self) -> bool:
        """Bezpieczny zapis aktywnej zakładki. Zwraca True, jeśli zapisano."""
        path = self._get_active_path()
        if not path:
            return self.save_as()

        # FIX31: nie zapisujemy zakładki, której treść nie pochodzi z pliku
        try:
            tab = self.editor.get_active_tab()
        except Exception:
            tab = None
        if tab is not None and (tab.loading or tab.load_error):
            messagebox.showwarning(
                "Zapis zablokowany",
                "Ten plik nie został poprawnie wczytany "
                + ("(trwa wczytywanie)." if tab.loading else f"\n\n{tab.load_error}")
                + "\n\nZapis został zablokowany, żeby nie nadpisać pliku na dysku.",
            )
            return False

        try:
            data = self._get_active_editor_content()

            if not self._confirm_suspicious_save(path, data):
                return False

            used = self._atomic_write(path, data)

            try:
                self.editor.set_active_modified(False)
            except Exception:
                try:
                    self.editor.editor.modified = False
                except Exception:
                    swallow('main_window')

            try:
                if tab is not None:
                    tab.content = data
            except Exception:
                swallow('main_window')

            self.current_file = path
            self.file_lbl.config(text=os.path.basename(path))
            self.title(f"{os.path.basename(path)} – StudioINOcompare")

            try:
                self.settings.add_recent_file(path)
                self._update_recent_menu()
            except Exception:
                swallow('main_window')

            logger.info(f"Zapisano plik: {path} ({used})")
            return True
        except Exception as e:
            logger.error(f"Błąd zapisu pliku: {e}")
            messagebox.showerror("Błąd", str(e))
            return False

    def _save_tab_by_id(self, tab_id: str) -> bool:
        """Callback MultiFileEditor: zapis zakładki przed jej zamknięciem."""
        try:
            if self.editor.current_tab != tab_id:
                self.editor.switch_to(tab_id)
        except Exception:
            swallow('main_window')
        return self.save_file()

    def save_as(self) -> bool:
        """Zapisz jako"""
        path = filedialog.asksaveasfilename(
            defaultextension=".ino",
            filetypes=[
                ("Arduino", "*.ino"),
                ("C++", "*.cpp"),
                ("Nagłówki", "*.h"),
                ("Wszystkie", "*.*"),
            ],
        )
        if not path:
            return False

        self.current_file = path
        try:
            self.editor.set_active_path(path)
            tab = self.editor.get_active_tab()
            if tab is not None:
                # Nowa ścieżka = nowy plik: domyślny format, zakładka edytowalna
                tab.encoding, tab.newline, tab.bom = "utf-8", "\n", False
                tab.load_error = None
                tab.loading = False
        except Exception:
            swallow('main_window')

        self.file_lbl.config(text=os.path.basename(path))
        self.title(f"{os.path.basename(path)} – StudioINOcompare")

        try:
            self.settings.add_recent_file(path)
            self._update_recent_menu()
        except Exception:
            swallow('main_window')

        return self.save_file()
           
           
    def _open_file_common(self, path: str, goto_line: int | None = None) -> None:
        """
        Wspólne otwieranie pliku do edytora + pełna aktualizacja UI.
        Tu jest JEDYNE miejsce gdzie:
        - otwieramy plik w MultiFileEditor
        - ustawiamy current_file
        - robimy refresh()
        - podpinamy eventy do aktywnego Text
        - aktualizujemy Ln/Col
        - wymuszamy highlight
        """
        try:
            if not path or not os.path.exists(path):
                return

            # 1) Otwórz w tabie
            self.editor.open_file_in_tab(path)

            # 2) Zapamiętaj jako current_file
            self.current_file = path

            # 3) Przełącz notebook na edytor
            try:
                self.notebook.select(0)
            except Exception:
                swallow('main_window')

            # 4) Skok do linii jeśli potrzeba
            if goto_line is not None:
                try:
                    self.editor.goto_line(int(goto_line))
                except Exception:
                    swallow('main_window')

            # 5) Odśwież analizę i panele
            try:
                self.refresh()
            except Exception:
                swallow('main_window')

            # 6) PODPIĘCIE EVENTÓW DO AKTYWNEGO TABU
            # (ważne: po otwarciu i po refresh)
            self.after(20, self._bind_editor_events)
            self.after(40, self._update_pos)
            self.after(70, self._force_highlight_now)

        except Exception as e:
            logger.error(f"_open_file_common error: {e}")

    def _dirty_saveable_tabs(self) -> list:
        """Zmodyfikowane zakładki, które mają plik na dysku i dają się zapisać."""
        out = []
        try:
            cur = self.editor.current_tab
            for tid, tab in self.editor.tabs.items():
                if not tab.path or tab.loading or tab.load_error:
                    continue
                mod = bool(tab.modified)
                if tid == cur:
                    mod = mod or bool(getattr(self.editor.editor, "modified", False))
                if mod:
                    out.append(tid)
        except Exception as e:
            logger.debug(f"_dirty_saveable_tabs: {e}")
        return out

    def _write_tab_to_disk(self, tid: str) -> bool:
        """Zapisuje zakładkę bez przełączania widoku (format pliku zachowany)."""
        tab = self.editor.tabs[tid]
        if tid == self.editor.current_tab:
            data = self.editor.editor.get_content()
        else:
            data = tab.content or ""
        if not self._confirm_suspicious_save(tab.path, data):
            return False
        used = write_text_file(tab.path, data, encoding=tab.encoding, newline=tab.newline, bom=tab.bom)
        tab.encoding = used
        tab.content = data
        self.editor.mark_modified(tid, False)
        if tid == self.editor.current_tab:
            self.editor.editor.modified = False
        logger.info(f"FIX36: zapisano przed kompilacją: {tab.path}")
        return True

    def _save_before_build(self, kind: str = "kompilacja"):
        """
        FIX36: arduino-cli kompiluje pliki Z DYSKU – niezapisane zmiany w edytorze
        nie trafiały do kompilacji ani na płytkę. Przed kompilacją/uploadem:
        - ustawienie save_before_build=True (domyślnie): zapis automatyczny,
        - False: pytanie Zapisz / Kompiluj bez zapisu / Anuluj.
        Zwraca (ok, [nazwy zapisanych plików]); ok=False → przerwij.
        """
        dirty = self._dirty_saveable_tabs()
        if not dirty:
            return True, []
        names = [os.path.basename(self.editor.tabs[t].path) for t in dirty]
        if not bool(self.settings.get("save_before_build", True)):
            ans = messagebox.askyesnocancel(
                "Niezapisane zmiany",
                f"{kind.capitalize()} użyje plików z dysku.\n\nNiezapisane zmiany w:\n  • "
                + "\n  • ".join(names)
                + "\n\nTak – zapisz i kontynuuj\nNie – kontynuuj ze starą wersją z dysku\nAnuluj – przerwij")
            if ans is None:
                return False, []
            if ans is False:
                return True, []
        saved = []
        for tid in dirty:
            try:
                if not self._write_tab_to_disk(tid):
                    return False, saved
                saved.append(os.path.basename(self.editor.tabs[tid].path))
            except Exception as e:
                logger.error(f"Zapis przed kompilacją nie powiódł się: {e}")
                messagebox.showerror("Zapis przed kompilacją",
                                     f"Nie udało się zapisać pliku:\n{self.editor.tabs[tid].path}\n\n{e}\n\n"
                                     f"{kind.capitalize()} przerwana.")
                return False, saved
        return True, saved

    def _toggle_save_before_build(self) -> None:
        self.settings.set("save_before_build", bool(self.save_before_build_var.get()))
        self.settings.save()
    
    def _update_recent_menu(self) -> None:
        """Odświeża menu 'Ostatnie pliki'."""
        try:
            if not hasattr(self, "recent_menu") or self.recent_menu is None:
                return
            self.recent_menu.delete(0, "end")
            recent = self.settings.get("recent_files", [])
            if not isinstance(recent, list):
                recent = []
            cleaned = []
            seen = set()
            for p in recent:
                if not isinstance(p, str) or not p.strip():
                    continue
                pp = os.path.normpath(p)
                if pp in seen:
                    continue
                seen.add(pp)
                if os.path.exists(pp):
                    cleaned.append(pp)
            cleaned = cleaned[:Config.MAX_RECENT_FILES]
            self.settings.set("recent_files", cleaned)
            if not cleaned:
                self.recent_menu.add_command(label="(brak)", state="disabled")
                return
            for p in cleaned:
                name = os.path.basename(p)
                label = f"{name}   —   {p}"
                # POPRAWIONE: używamy domknięcia z domyślnym argumentem
                self.recent_menu.add_command(label=label, command=lambda path=p: self._open_recent(path))
            self.recent_menu.add_separator()
            self.recent_menu.add_command(label="Wyczyść listę", command=self._clear_recent)
        except Exception as e:
            logger.error(f"_update_recent_menu error: {e}")

    def _open_recent(self, path: str) -> None:
        """Otwórz plik z listy recent."""
        self._open_file_common(path)

    def _clear_recent(self) -> None:
        """Czyści listę recent."""
        try:
            self.settings.set("recent_files", [])
            self._update_recent_menu()
            self.settings.save()
        except Exception as e:
            logger.error(f"_clear_recent error: {e}")
       
    def _modified_tab_ids(self) -> list:
        """Zakładki z niezapisanymi zmianami (wszystkie, nie tylko aktywna)."""
        ids = []
        try:
            cur = self.editor.current_tab
            for tid, tab in self.editor.tabs.items():
                mod = bool(getattr(tab, "modified", False))
                if tid == cur:
                    mod = mod or bool(getattr(self.editor.editor, "modified", False))
                if mod:
                    ids.append(tid)
        except Exception:
            swallow('main_window')
        return ids
