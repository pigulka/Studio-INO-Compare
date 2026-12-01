#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FindDialog - FIX39 (Results list + reliable jump for MultiFileEditor)
====================================================================

Bazuje na Twojej wersji "FIX36_SCOPE_PROJECT + lista wyników" (czyli FIX37_RESULTS_LIST),
ale naprawia krytyczne błędy, które blokowały skok do linii i psuły wyszukiwanie:

1) Naprawione wklejenie/indentacja:
   - _set_active_text() było urwane i "połknęło" _get_active_file_path()

2) Naprawione brakujące metody:
   - _get_text_widget() (alias do aktywnego widgetu Text)

3) Skok do linii działa "pewnie" w Twojej architekturze:
   - Jeśli parent.editor (MultiFileEditor) ma goto_line(ln, col) -> używamy tego
     (to jest najlepsze, bo CodeEditor może mieć własne mechanizmy)
   - W przeciwnym razie fallback na tk.Text: see + mark_set.

4) Lista wyników:
   - Double-click na liście -> skok do wyniku + highlight
   - Klik -> status z nazwą pliku i linią

5) Scope:
   - active / tabs / project (jak chciałeś)

Plik do podmiany:
  ui/dialogs/find_dialog.py
"""

from core.safe import swallow
import tkinter as tk
from tkinter import ttk
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple


class FindDialog(tk.Toplevel):
    FIND_DIALOG_VERSION = "FIX39_RESULTS_JUMP_OK"

    def __init__(self, parent, editor: Any, theme: Dict[str, str]):
        super().__init__(parent)

        self.parent = parent
        self.editor = editor
        self.theme = theme or {}

        # active matches (offsety w aktywnym pliku)
        self.matches: List[int] = []
        self.current: int = -1

        # global payload dla tabs/project:
        # lista dictów: {scope, tab_id?, file_path?, pos, line, col, line_text}
        self._global_payload: List[Dict[str, Any]] = []
        self._global_current: int = -1

        # payload dla listy wyników (to, co klikasz)
        self._results_payload: List[Dict[str, Any]] = []

        self.title("Znajdź i zamień")
        self.configure(bg=self.theme.get("bg", "#1e1e1e"))
        self.transient(parent)
        self.resizable(True, True)

        self._build()

        self.update_idletasks()
        w = max(720, self.winfo_reqwidth() + 10)
        h = max(360, self.winfo_reqheight() + 10)
        self.geometry(f"{w}x{h}")
        self.minsize(w, h)

        try:
            self.find_entry.focus_set()
        except Exception:
            swallow('find_dialog')

        try:
            import logging
            logging.getLogger("ArduinoEditor").info(f"[FindDialog] Loaded {self.FIND_DIALOG_VERSION}")
        except Exception:
            swallow('find_dialog')

    # -------------------------------------------------------------------------
    # UI
    # -------------------------------------------------------------------------
    def _build(self) -> None:
        self.grid_columnconfigure(1, weight=1)

        # FIND
        tk.Label(self, text="Znajdź:",
                 bg=self.theme.get("bg", "#1e1e1e"),
                 fg=self.theme.get("fg", "#d4d4d4")).grid(row=0, column=0, padx=10, pady=8, sticky="e")

        self.find_var = tk.StringVar()
        self.find_entry = tk.Entry(
            self,
            textvariable=self.find_var,
            width=44,
            bg=self.theme.get("bg", "#1e1e1e"),
            fg=self.theme.get("fg", "#d4d4d4"),
            insertbackground=self.theme.get("fg", "#d4d4d4"),
        )
        self.find_entry.grid(row=0, column=1, columnspan=3, padx=10, pady=8, sticky="ew")

        # REPLACE
        tk.Label(self, text="Zamień na:",
                 bg=self.theme.get("bg", "#1e1e1e"),
                 fg=self.theme.get("fg", "#d4d4d4")).grid(row=1, column=0, padx=10, pady=5, sticky="e")

        self.repl_var = tk.StringVar()
        self.repl_entry = tk.Entry(
            self,
            textvariable=self.repl_var,
            width=44,
            bg=self.theme.get("bg", "#1e1e1e"),
            fg=self.theme.get("fg", "#d4d4d4"),
            insertbackground=self.theme.get("fg", "#d4d4d4"),
        )
        self.repl_entry.grid(row=1, column=1, columnspan=3, padx=10, pady=5, sticky="ew")

        # OPTIONS
        opt_frame = tk.Frame(self, bg=self.theme.get("bg", "#1e1e1e"))
        opt_frame.grid(row=2, column=0, columnspan=4, pady=5, sticky="w", padx=10)

        self.case_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opt_frame,
            text="Rozróżniaj wielkość liter",
            variable=self.case_var,
            bg=self.theme.get("bg", "#1e1e1e"),
            fg=self.theme.get("fg", "#d4d4d4"),
            selectcolor=self.theme.get("bg", "#1e1e1e"),
            activebackground=self.theme.get("bg", "#1e1e1e"),
        ).pack(side="left", padx=(0, 10))

        self.regex_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opt_frame,
            text="Regex",
            variable=self.regex_var,
            bg=self.theme.get("bg", "#1e1e1e"),
            fg=self.theme.get("fg", "#d4d4d4"),
            selectcolor=self.theme.get("bg", "#1e1e1e"),
            activebackground=self.theme.get("bg", "#1e1e1e"),
        ).pack(side="left", padx=(0, 10))

        # SCOPE
        tk.Label(opt_frame, text="Szukaj w:",
                 bg=self.theme.get("bg", "#1e1e1e"),
                 fg=self.theme.get("fg", "#d4d4d4")).pack(side="left", padx=(10, 6))

        self.scope_var = tk.StringVar(value="active")
        self.scope_combo = ttk.Combobox(
            opt_frame,
            textvariable=self.scope_var,
            values=["active", "tabs", "project"],
            width=22,
            state="readonly",
        )
        self.scope_combo.pack(side="left")
        self.scope_combo.bind("<<ComboboxSelected>>", lambda e: self._on_scope_change())

        self.scope_hint = tk.StringVar(value="active = tylko bieżąca zakładka")
        tk.Label(self, textvariable=self.scope_hint,
                 bg=self.theme.get("bg", "#1e1e1e"),
                 fg=self.theme.get("fg", "#d4d4d4")).grid(row=3, column=0, columnspan=4, pady=(0, 6))

        # BUTTONS
        bf = tk.Frame(self, bg=self.theme.get("bg", "#1e1e1e"))
        bf.grid(row=4, column=0, columnspan=4, pady=10)

        for txt, cmd in [
            ("◀ Poprzedni", self.find_prev),
            ("Następny ▶", self.find_next),
            ("Zamień", self.replace_one),
            ("Zamień wszystko", self.replace_all),
            ("Zamknij", self.destroy),
        ]:
            tk.Button(
                bf,
                text=txt,
                command=cmd,
                bg=self.theme.get("button", "#404040"),
                fg=self.theme.get("button_fg", "#ffffff"),
                relief="flat",
                padx=6,
            ).pack(side="left", padx=3)

        # STATUS
        self.status = tk.StringVar(value="")
        tk.Label(self, textvariable=self.status,
                 bg=self.theme.get("bg", "#1e1e1e"),
                 fg=self.theme.get("fg", "#d4d4d4")).grid(row=5, column=0, columnspan=4, pady=(4, 8))

        # RESULTS LIST
        self.results_var = tk.StringVar(value=[])
        self.results_list = tk.Listbox(
            self,
            listvariable=self.results_var,
            height=10,
            bg=self.theme.get("bg2", self.theme.get("bg", "#1e1e1e")),
            fg=self.theme.get("fg", "#d4d4d4"),
            selectbackground=self.theme.get("select_bg", "#007acc"),
            selectforeground=self.theme.get("fg", "#d4d4d4"),
            activestyle="none",
            exportselection=False,
        )
        self.results_list.grid(row=6, column=0, columnspan=4, padx=10, pady=(0, 8), sticky="nsew")

        sb = tk.Scrollbar(self, orient="vertical", command=self.results_list.yview)
        sb.grid(row=6, column=4, sticky="ns", pady=(0, 8))
        self.results_list.configure(yscrollcommand=sb.set)

        self.grid_rowconfigure(6, weight=1)

        self.results_list.bind("<<ListboxSelect>>", lambda e: self._on_result_select())
        self.results_list.bind("<Double-Button-1>", lambda e: self._on_result_activate())

        # binds
        self.find_entry.bind("<Return>", lambda e: self.find_next())
        self.find_entry.bind("<Shift-Return>", lambda e: self.find_prev())
        self.bind("<Escape>", lambda e: self.destroy())

    def _on_scope_change(self) -> None:
        val = self.scope_var.get()
        if val == "active":
            self.scope_hint.set("active = tylko bieżąca zakładka")
        elif val == "tabs":
            self.scope_hint.set("tabs = wszystkie otwarte zakładki")
        else:
            self.scope_hint.set("project = folder aktualnego pliku (.ino/.h/.cpp)")

        self.matches = []
        self.current = -1
        self._global_payload = []
        self._global_current = -1
        self._clear_highlight_active()
        self._clear_results_list()
        self.status.set("")

    # -------------------------------------------------------------------------
    # Helpers: tabs manager / editor widget
    # -------------------------------------------------------------------------
    def _get_tabs_manager(self) -> Optional[Any]:
        try:
            if hasattr(self.parent, "editor"):
                return getattr(self.parent, "editor")
        except Exception:
            swallow('find_dialog')
        return None

    def _get_text_widget_active(self) -> Optional[tk.Text]:
        # 1) direct
        try:
            if isinstance(self.editor, tk.Text):
                return self.editor
        except Exception:
            swallow('find_dialog')

        # 2) wrapper
        for attr in ("text", "widget", "_text"):
            try:
                w = getattr(self.editor, attr, None)
                if isinstance(w, tk.Text):
                    return w
            except Exception:
                swallow('find_dialog')

        # 3) tabs manager
        mgr = self._get_tabs_manager()
        if mgr and hasattr(mgr, "get_active_text_widget"):
            try:
                w = mgr.get_active_text_widget()
                if isinstance(w, tk.Text):
                    return w
            except Exception:
                swallow('find_dialog')

        return None

    def _get_text_widget(self) -> Optional[tk.Text]:
        """Alias kompatybilny z Twoimi starymi wywołaniami."""
        return self._get_text_widget_active()

    def _get_active_text(self) -> str:
        w = self._get_text_widget_active()
        if not w:
            return ""
        try:
            return w.get("1.0", "end-1c")
        except Exception:
            return ""

    def _set_active_text(self, new_content: str) -> None:
        w = self._get_text_widget_active()
        if not w:
            return
        try:
            w.delete("1.0", "end")
            w.insert("1.0", new_content)
        except Exception:
            swallow('find_dialog')

    def _get_active_file_path(self) -> str:
        """Zwraca ścieżkę aktualnego pliku (jeśli istnieje)."""
        try:
            mgr = self._get_tabs_manager()
            if mgr and hasattr(mgr, "get_active_path"):
                p = mgr.get_active_path()
                return str(p) if p else ""
        except Exception:
            swallow('find_dialog')
        return ""

    def _get_all_open_tab_ids(self) -> List[str]:
        mgr = self._get_tabs_manager()
        if not mgr:
            return []
        try:
            tabs = getattr(mgr, "tabs", None)
            if isinstance(tabs, dict):
                return list(tabs.keys())
        except Exception:
            swallow('find_dialog')
        return []

    def _switch_to_tab(self, tab_id: str) -> bool:
        mgr = self._get_tabs_manager()
        if not mgr:
            return False
        for meth in ("switch_to", "switch_to_tab", "select_tab", "set_active_tab"):
            try:
                if hasattr(mgr, meth):
                    getattr(mgr, meth)(tab_id)
                    return True
            except Exception:
                swallow('find_dialog')
        return False

    def _get_path_for_tab(self, tab_id: str) -> Optional[str]:
        mgr = self._get_tabs_manager()
        if not mgr:
            return None
        try:
            tabs = getattr(mgr, "tabs", None)
            if isinstance(tabs, dict) and tab_id in tabs:
                tab = tabs[tab_id]
                p = getattr(tab, "path", None)
                return str(p) if p else None
        except Exception:
            swallow('find_dialog')
        return None

    def _get_project_folder(self) -> Optional[Path]:
        mgr = self._get_tabs_manager()
        if not mgr:
            return None
        try:
            p = mgr.get_active_path() if hasattr(mgr, "get_active_path") else None
            if not p:
                return None
            p = Path(str(p))
            if p.exists():
                return p.parent
        except Exception:
            swallow('find_dialog')
        return None

    # -------------------------------------------------------------------------
    # Search core
    # -------------------------------------------------------------------------
    def _build_match_list_for_text(self, content: str, term: str) -> List[int]:
        if not term:
            return []
        matches: List[int] = []

        if self.regex_var.get():
            try:
                flags = 0 if self.case_var.get() else re.IGNORECASE
                for m in re.finditer(term, content, flags):
                    matches.append(m.start())
            except re.error as e:
                self.status.set(f"Błąd regex: {e}")
                return []
        else:
            search_content = content if self.case_var.get() else content.lower()
            search_term = term if self.case_var.get() else term.lower()
            start = 0
            while True:
                pos = search_content.find(search_term, start)
                if pos == -1:
                    break
                matches.append(pos)
                start = pos + 1

        return matches

    def _offset_to_line_col(self, content: str, pos: int) -> Tuple[int, int]:
        line = content[:pos].count("\n") + 1
        last_nl = content[:pos].rfind("\n")
        col = pos if last_nl == -1 else pos - last_nl - 1
        return line, col

    def _get_line_text(self, content: str, line: int) -> str:
        try:
            lines = content.splitlines()
            if 1 <= line <= len(lines):
                return lines[line - 1].strip()
        except Exception:
            swallow('find_dialog')
        return ""

    def _clear_highlight_active(self) -> None:
        w = self._get_text_widget_active()
        if not w:
            return
        try:
            w.tag_remove("found", "1.0", "end")
            w.tag_remove("current_found", "1.0", "end")
        except Exception:
            swallow('find_dialog')

    def _highlight_in_widget(self, w: tk.Text, content: str, term: str, matches: List[int], current_index: int) -> None:
        try:
            w.tag_remove("found", "1.0", "end")
            w.tag_remove("current_found", "1.0", "end")
        except Exception:
            swallow('find_dialog')

        if not term or not matches:
            return

        warn_bg = self.theme.get("warn_bg", "#555500")
        sel_bg = self.theme.get("select_bg", "#007acc")

        for i, pos in enumerate(matches):
            line, col = self._offset_to_line_col(content, pos)
            end_col = col + len(term)
            tag = "current_found" if i == current_index else "found"
            try:
                w.tag_add(tag, f"{line}.{col}", f"{line}.{end_col}")
            except Exception:
                swallow('find_dialog')

        try:
            w.tag_configure("found", background=warn_bg)
            w.tag_configure("current_found", background=sel_bg)
        except Exception:
            swallow('find_dialog')

    def _goto_line_col(self, line: int, col: int = 0) -> None:
        """
        Najpewniejszy skok w Twojej architekturze:
        - preferuj MultiFileEditor.goto_line(line, col)
        - fallback: tk.Text see/mark_set
        """
        mgr = self._get_tabs_manager()
        if mgr and hasattr(mgr, "goto_line"):
            try:
                mgr.goto_line(int(line), int(col))
                return
            except Exception:
                swallow('find_dialog')

        w = self._get_text_widget_active()
        if not w:
            return
        try:
            w.see(f"{line}.{col}")
            w.mark_set("insert", f"{line}.{col}")
            w.focus_set()
        except Exception:
            swallow('find_dialog')

    def _goto_in_active_widget(self, pos: int, matches: List[int], current_index: int) -> None:
        term = self.find_var.get().strip()
        content = self._get_active_text()
        w = self._get_text_widget_active()
        if not w:
            return

        line, col = self._offset_to_line_col(content, pos)

        self._goto_line_col(line, col)
        self._highlight_in_widget(w, content, term, matches, current_index)

    # -------------------------------------------------------------------------
    # Results list helpers
    # -------------------------------------------------------------------------
    def _clear_results_list(self) -> None:
        self._results_payload = []
        try:
            self.results_var.set([])
        except Exception:
            swallow('find_dialog')

    def _set_results_list(self, items: List[str], payload: List[Dict[str, Any]]) -> None:
        self._results_payload = payload or []
        try:
            self.results_var.set(items or [])
        except Exception:
            swallow('find_dialog')

    def _on_result_select(self) -> None:
        try:
            sel = self.results_list.curselection()
            if not sel:
                return
            idx = int(sel[0])
            if idx < 0 or idx >= len(self._results_payload):
                return
            p = self._results_payload[idx]
            fp = p.get("file_path") or ""
            ln = p.get("line", 0)
            self.status.set(f"Wynik: {os.path.basename(fp) if fp else '(aktywny)'}  (linia {ln})")
        except Exception:
            swallow('find_dialog')

    def _on_result_activate(self) -> None:
        try:
            sel = self.results_list.curselection()
            if not sel:
                return
            idx = int(sel[0])
            if idx < 0 or idx >= len(self._results_payload):
                return
            p = self._results_payload[idx]
            self._jump_to_payload(p)
        except Exception:
            swallow('find_dialog')

    def _jump_to_payload(self, p: Dict[str, Any]) -> None:
        scope = p.get("scope") or "active"

        # 1) tabs -> przełącz zakładkę
        if scope == "tabs":
            tab_id = p.get("tab_id")
            if tab_id:
                self._switch_to_tab(tab_id)

        # 2) project -> otwórz plik w zakładce (jeśli trzeba)
        if scope == "project":
            fp = p.get("file_path")
            if fp:
                mgr = self._get_tabs_manager()
                if mgr and hasattr(mgr, "open_file_in_tab"):
                    try:
                        mgr.open_file_in_tab(fp)
                    except Exception:
                        swallow('find_dialog')

        # 3) skok + highlight
        try:
            line = int(p.get("line", 1))
            col = int(p.get("col", 0))
        except Exception:
            line, col = 1, 0

        self._goto_line_col(line, col)

        # highlight: jeśli mamy pos i jesteśmy w aktywnym dokumencie
        try:
            pos = int(p.get("pos", -1))
        except Exception:
            pos = -1

        term = self.find_var.get().strip()
        if term and pos >= 0:
            content = self._get_active_text()
            matches = self._build_match_list_for_text(content, term)
            cur_idx = 0
            for i, mp in enumerate(matches):
                if mp == pos:
                    cur_idx = i
                    break
            w = self._get_text_widget_active()
            if w:
                self._highlight_in_widget(w, content, term, matches, cur_idx)

    # -------------------------------------------------------------------------
    # ACTIVE scope
    # -------------------------------------------------------------------------
    def _build_results_for_active(self, content: str, matches: List[int]) -> None:
        fp = self._get_active_file_path()
        base = os.path.basename(fp) if fp else "(Nowy)"
        items: List[str] = []
        payload: List[Dict[str, Any]] = []
        max_items = 800

        for pos in matches[:max_items]:
            line, col = self._offset_to_line_col(content, pos)
            line_text = self._get_line_text(content, line)
            items.append(f"[ACTIVE] {base}  L{line}: {line_text[:140]}")
            payload.append({
                "scope": "active",
                "pos": pos,
                "line": line,
                "col": col,
                "file_path": fp,
            })

        self._set_results_list(items, payload)

    def _search_active_next(self) -> None:
        term = self.find_var.get().strip()
        if not term:
            self.status.set("Wpisz tekst")
            return

        content = self._get_active_text()
        self.matches = self._build_match_list_for_text(content, term)

        self._build_results_for_active(content, self.matches)

        if not self.matches:
            self.current = -1
            self._clear_highlight_active()
            self.status.set("Nie znaleziono")
            return

        self.current = (self.current + 1) % len(self.matches)
        self._goto_in_active_widget(self.matches[self.current], self.matches, self.current)
        self.status.set(f"[Aktywny] {self.current + 1} / {len(self.matches)}")

    def _search_active_prev(self) -> None:
        term = self.find_var.get().strip()
        if not term:
            self.status.set("Wpisz tekst")
            return

        content = self._get_active_text()
        self.matches = self._build_match_list_for_text(content, term)

        self._build_results_for_active(content, self.matches)

        if not self.matches:
            self.current = -1
            self._clear_highlight_active()
            self.status.set("Nie znaleziono")
            return

        self.current = (self.current - 1) % len(self.matches)
        self._goto_in_active_widget(self.matches[self.current], self.matches, self.current)
        self.status.set(f"[Aktywny] {self.current + 1} / {len(self.matches)}")

    # -------------------------------------------------------------------------
    # TABS scope
    # -------------------------------------------------------------------------
    def _rebuild_global_tabs(self) -> None:
        term = self.find_var.get().strip()
        self._global_payload = []
        self._global_current = -1
        if not term:
            return

        mgr = self._get_tabs_manager()
        if not mgr:
            return

        tab_ids = self._get_all_open_tab_ids()
        if not tab_ids:
            return

        # upewnij się że aktywny tab ma aktualny content
        try:
            if hasattr(mgr, "current_tab") and mgr.current_tab in mgr.tabs and hasattr(mgr, "get_active_content"):
                mgr.tabs[mgr.current_tab].content = mgr.get_active_content()
        except Exception:
            swallow('find_dialog')

        for tid in tab_ids:
            try:
                tab = mgr.tabs[tid]
                content = str(getattr(tab, "content", "") or "")
            except Exception:
                continue

            file_path = self._get_path_for_tab(tid) or ""
            base = os.path.basename(file_path) if file_path else tid

            hits = self._build_match_list_for_text(content, term)
            for pos in hits:
                line, col = self._offset_to_line_col(content, pos)
                line_text = self._get_line_text(content, line)
                self._global_payload.append({
                    "scope": "tabs",
                    "tab_id": tid,
                    "file_path": file_path,
                    "pos": pos,
                    "line": line,
                    "col": col,
                    "line_text": line_text,
                    "label_base": base,
                })

        # lista wyników
        items: List[str] = []
        payload: List[Dict[str, Any]] = []
        max_items = 1200
        for p in self._global_payload[:max_items]:
            base = p.get("label_base", "")
            items.append(f"[TABS] {base}  L{p.get('line', 0)}: {str(p.get('line_text',''))[:140]}")
            payload.append(p)

        self._set_results_list(items, payload)

        if self._global_payload:
            self._global_current = -1

    def _goto_global_tabs(self) -> None:
        if not self._global_payload or self._global_current < 0:
            return
        p = self._global_payload[self._global_current]
        self._jump_to_payload(p)
        self.status.set(f"[Zakładki] {self._global_current + 1} / {len(self._global_payload)}")

    def _search_tabs_next(self) -> None:
        term = self.find_var.get().strip()
        if not term:
            self.status.set("Wpisz tekst")
            return

        self._rebuild_global_tabs()
        if not self._global_payload:
            self.status.set("Nie znaleziono w zakładkach")
            return

        self._global_current = (self._global_current + 1) % len(self._global_payload)
        self._goto_global_tabs()

    def _search_tabs_prev(self) -> None:
        term = self.find_var.get().strip()
        if not term:
            self.status.set("Wpisz tekst")
            return

        self._rebuild_global_tabs()
        if not self._global_payload:
            self.status.set("Nie znaleziono w zakładkach")
            return

        self._global_current = (self._global_current - 1) % len(self._global_payload)
        self._goto_global_tabs()

    # -------------------------------------------------------------------------
    # PROJECT scope
    # -------------------------------------------------------------------------
    def _iter_project_files(self) -> List[Path]:
        folder = self._get_project_folder()
        if not folder:
            return []

        exts = {".ino", ".h", ".hpp", ".c", ".cpp", ".cc"}
        out: List[Path] = []
        try:
            for p in folder.iterdir():
                if p.is_file() and p.suffix.lower() in exts:
                    out.append(p)
        except Exception:
            return []

        out.sort(key=lambda x: x.name.lower())
        return out

    def _read_file_text(self, path: Path) -> str:
        try:
            from core.file_io import read_text_file  # FIX31: cp1250 bez gubienia znaków
            return read_text_file(str(path)).text
        except Exception:
            return ""

    def _rebuild_global_project(self) -> None:
        term = self.find_var.get().strip()
        self._global_payload = []
        self._global_current = -1
        if not term:
            return

        files = self._iter_project_files()
        if not files:
            return

        for fp in files:
            content = self._read_file_text(fp)
            if not content:
                continue

            hits = self._build_match_list_for_text(content, term)
            for pos in hits:
                line, col = self._offset_to_line_col(content, pos)
                line_text = self._get_line_text(content, line)
                self._global_payload.append({
                    "scope": "project",
                    "file_path": str(fp),
                    "pos": pos,
                    "line": line,
                    "col": col,
                    "line_text": line_text,
                })

        # lista wyników
        items: List[str] = []
        payload: List[Dict[str, Any]] = []
        max_items = 2000
        for p in self._global_payload[:max_items]:
            items.append(f"[PROJECT] {os.path.basename(p.get('file_path',''))}  L{p.get('line',0)}: {str(p.get('line_text',''))[:140]}")
            payload.append(p)

        self._set_results_list(items, payload)

        if self._global_payload:
            self._global_current = -1

    def _goto_global_project(self) -> None:
        if not self._global_payload or self._global_current < 0:
            return
        p = self._global_payload[self._global_current]
        self._jump_to_payload(p)

        try:
            fp = p.get("file_path", "")
            name = os.path.basename(fp) if fp else ""
        except Exception:
            name = ""

        self.status.set(f"[Projekt] {self._global_current + 1} / {len(self._global_payload)} | {name}")

    def _search_project_next(self) -> None:
        term = self.find_var.get().strip()
        if not term:
            self.status.set("Wpisz tekst")
            return

        self._rebuild_global_project()
        if not self._global_payload:
            self.status.set("Nie znaleziono w folderze projektu")
            return

        self._global_current = (self._global_current + 1) % len(self._global_payload)
        self._goto_global_project()

    def _search_project_prev(self) -> None:
        term = self.find_var.get().strip()
        if not term:
            self.status.set("Wpisz tekst")
            return

        self._rebuild_global_project()
        if not self._global_payload:
            self.status.set("Nie znaleziono w folderze projektu")
            return

        self._global_current = (self._global_current - 1) % len(self._global_payload)
        self._goto_global_project()

    # -------------------------------------------------------------------------
    # Public actions
    # -------------------------------------------------------------------------
    def find_next(self) -> None:
        scope = self.scope_var.get()
        if scope == "tabs":
            self._search_tabs_next()
        elif scope == "project":
            self._search_project_next()
        else:
            self._search_active_next()

    def find_prev(self) -> None:
        scope = self.scope_var.get()
        if scope == "tabs":
            self._search_tabs_prev()
        elif scope == "project":
            self._search_project_prev()
        else:
            self._search_active_prev()

    def replace_one(self) -> None:
        # Replace tylko aktywny (bezpiecznie)
        if self.scope_var.get() != "active":
            self.status.set("Zamiana działa tylko dla aktywnej zakładki (bezpiecznie).")
            return

        if not self.matches or self.current < 0:
            self.find_next()
            return

        term = self.find_var.get().strip()
        repl = self.repl_var.get()
        if not term:
            return

        w = self._get_text_widget_active()
        if not w:
            return

        content = self._get_active_text()
        pos = self.matches[self.current]
        line, col = self._offset_to_line_col(content, pos)

        try:
            w.delete(f"{line}.{col}", f"{line}.{col + len(term)}")
            w.insert(f"{line}.{col}", repl)
        except Exception:
            return

        self.matches = []
        self.current = -1
        self.status.set("Zamieniono 1 wystąpienie")
        self.find_next()

    def replace_all(self) -> None:
        # Replace-all tylko aktywny (bezpiecznie)
        if self.scope_var.get() != "active":
            self.status.set("Zamiana działa tylko dla aktywnej zakładki (bezpiecznie).")
            return

        term = self.find_var.get().strip()
        repl = self.repl_var.get()
        if not term:
            return

        content = self._get_active_text()

        if self.regex_var.get():
            try:
                flags = 0 if self.case_var.get() else re.IGNORECASE
                new_content, count = re.subn(term, repl, content, flags=flags)
            except re.error as e:
                self.status.set(f"Błąd regex: {e}")
                return
        elif self.case_var.get():
            new_content = content.replace(term, repl)
            count = content.count(term)
        else:
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            new_content, count = pattern.subn(repl, content)

        self._set_active_text(new_content)
        self.matches = []
        self.current = -1
        self.status.set(f"Zamieniono {count} wystąpień")
