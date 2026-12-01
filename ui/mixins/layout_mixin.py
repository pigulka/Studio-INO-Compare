#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Auto-wydzielone z ui/main_window.py (FIX39)."""

from core.safe import swallow
import os
from typing import Optional

from core.logger import logger
# FIX33: importy brakujące po podziale monolitu (NameError w runtime)
from core.constants import ESP32_FQBN_LIST


class LayoutMixin:
    """Widoki i panele: przełączanie widoków, ukrywanie paneli, nagłówek."""

    def show_view(self, key: str) -> None:
        """Pokazuje widok w części centralnej (dawne notebook.select)."""
        v = self.notebook.get(key)
        if v is None or v.area != "center":
            return
        for other in self.notebook.views("center"):
            if other.key != key:
                other.frame.pack_forget()
        v.frame.pack(fill='both', expand=True)
        changed = self.notebook.current_center != key
        self.notebook.current_center = key
        try:
            self.rail.set_active(key)
        except Exception:
            swallow('main_window')
        if changed:
            self.notebook._notify()

    def show_bottom(self, key: str) -> None:
        """Pokazuje zakładkę w panelu dolnym (Kompilacja / Monitor portu)."""
        if not self._pane_visible(self.vpane, self.bottom_panel):
            self.toggle_bottom_panel(force=True)
        self.bottom_panel.show(key)

    def _pane_visible(self, pane, child) -> bool:
        try:
            return not bool(int(pane.panecget(child, "hide")))
        except Exception:
            return True

    def _set_pane(self, pane, child, visible: bool, setting: str) -> None:
        try:
            pane.paneconfigure(child, hide=not visible)
        except Exception:
            swallow('main_window')
        self.settings.set(setting, bool(visible))
        self.settings.save()

    def toggle_sidebar(self) -> None:
        self._set_pane(self.hpane, self.sidebar, not self._pane_visible(self.hpane, self.sidebar), "ui_show_sidebar")

    def toggle_inspector(self) -> None:
        self._set_pane(self.hpane, self.inspector, not self._pane_visible(self.hpane, self.inspector), "ui_show_inspector")

    def toggle_bottom_panel(self, force: Optional[bool] = None) -> None:
        visible = (not self._pane_visible(self.vpane, self.bottom_panel)) if force is None else bool(force)
        self._set_pane(self.vpane, self.bottom_panel, visible, "ui_show_bottom")

    def _restore_panel_visibility(self) -> None:
        for pane, child, key in ((self.hpane, self.sidebar, "ui_show_sidebar"),
                                 (self.hpane, self.inspector, "ui_show_inspector"),
                                 (self.vpane, self.bottom_panel, "ui_show_bottom")):
            try:
                pane.paneconfigure(child, hide=not bool(self.settings.get(key, True)))
            except Exception:
                swallow('main_window')

    def _refresh_header_board(self) -> None:
        """Nagłówek: płytka, FQBN, port i ścieżka projektu (odświeżane co 2 s)."""
        try:
            fqbn = self._get_default_fqbn() or ""
            name = ""
            for n, f in ESP32_FQBN_LIST:
                if f == fqbn:
                    name = n
            if not name and fqbn:
                name = fqbn.split(":")[-1].upper()
            port = self.settings.get("last_port", "") or ""
            self.header.set_board(name, fqbn, port)
            self.statusbar.board_lbl.config(text=f"{name} · {port}" if port else name)
            path = self._get_active_path() if hasattr(self, "editor") else None
            project = os.path.basename(self.project_root) if getattr(self, "project_root", None) else ""
            fname = os.path.basename(path) if path else ""
            self.header.set_project(project or (fname and os.path.basename(os.path.dirname(path))) or "", fname)
        except Exception as e:
            logger.debug(f"_refresh_header_board: {e}")
        try:
            self.after(2000, self._refresh_header_board)
        except Exception:
            swallow('main_window')

    def _refresh_file_chrome(self) -> None:
        """Pasek stanu: tryb, format pliku."""
        try:
            tab = self.editor.get_active_tab()
            if tab is not None:
                self.statusbar.set_format(tab.encoding, tab.newline)
            self.statusbar.set_mode(self.editor.is_active_editable())
        except Exception:
            swallow('main_window')
