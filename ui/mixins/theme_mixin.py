#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Auto-wydzielone z ui/main_window.py (FIX39)."""

from core.safe import swallow
import tkinter as tk
from tkinter import ttk

from core.logger import logger
from ui.theme import Theme
# FIX33: importy brakujące po podziale monolitu (NameError w runtime)


class ThemeMixin:
    """Motyw i style ttk/Tk, przemalowanie okien."""

    def _apply_tk_defaults(self) -> None:
        """Domyślne opcje klasycznych widżetów Tk – płaski, nowoczesny wygląd (FIX35)."""
        try:
            from ui.theme import Fonts
            t = self.theme
            Fonts.ui_family(self)
            Fonts.mono_family(self)
            ui_font = Fonts.ui(10)
            self.option_add("*Font", ui_font)
            self.option_add("*Background", t['bg'])
            self.option_add("*Foreground", t['fg'])
            self.option_add("*insertBackground", t['fg'])
            self.option_add("*highlightThickness", 0)
            self.option_add("*highlightBackground", t['border'])
            self.option_add("*highlightColor", t['accent'])
            self.option_add("*selectBackground", t['select_bg'])
            self.option_add("*selectForeground", t['select_fg'])

            self.option_add("*Button.relief", "flat")
            self.option_add("*Button.borderWidth", 0)
            self.option_add("*Button.background", t['surface_hi'])
            self.option_add("*Button.activeBackground", t['border_hi'])
            self.option_add("*Button.activeForeground", t['fg'])
            self.option_add("*Button.padX", 10)
            self.option_add("*Button.padY", 4)
            self.option_add("*Button.cursor", "hand2")

            self.option_add("*Entry.relief", "flat")
            self.option_add("*Entry.background", t['entry_bg'])
            self.option_add("*Entry.highlightThickness", 1)

            self.option_add("*Text.Background", t['editor_bg'])
            self.option_add("*Text.Foreground", t['fg'])
            self.option_add("*Text.relief", "flat")
            self.option_add("*Text.borderWidth", 0)
            self.option_add("*Text.insertBackground", t['accent'])

            self.option_add("*Listbox.Background", t['bg2'])
            self.option_add("*Listbox.Foreground", t['fg'])
            self.option_add("*Listbox.relief", "flat")
            self.option_add("*Listbox.borderWidth", 0)
            self.option_add("*Listbox.activeStyle", "none")

            self.option_add("*Checkbutton.selectColor", t['bg3'])
            self.option_add("*Radiobutton.selectColor", t['bg3'])
            self.option_add("*Checkbutton.activeBackground", t['bg'])
            self.option_add("*Radiobutton.activeBackground", t['bg'])

            self.option_add("*Menu.relief", "flat")
            self.option_add("*Menu.borderWidth", 1)
            self.option_add("*Menu.background", t['menu_bg'])
            self.option_add("*Menu.foreground", t['menu_fg'])
            self.option_add("*Menu.activeBackground", t['menu_sel_bg'])
            self.option_add("*Menu.activeForeground", t['menu_sel_fg'])
            self.option_add("*Menu.activeBorderWidth", 0)

            self.option_add("*LabelFrame.relief", "flat")
            self.option_add("*Scale.troughColor", t['bg3'])
        except Exception:
            swallow('main_window')

    def _setup_styles(self) -> None:
        """Styl ttk: płaskie powierzchnie, cienkie paski przewijania, zakładki z podkreśleniem."""
        try:
            from ui.theme import Fonts
            style = ttk.Style(self)
            try:
                style.theme_use("clam")
            except Exception:
                swallow('main_window')
            t = self.theme
            bg, bg2, bg3 = t['bg'], t['bg2'], t['bg3']
            fg, fg2 = t['fg'], t['fg2']
            accent, border = t['accent'], t['border']
            hi = t['surface_hi']
            ui = Fonts.ui(10)

            style.configure(".", background=bg, foreground=fg, fieldbackground=t['entry_bg'],
                            bordercolor=border, lightcolor=bg, darkcolor=bg, troughcolor=bg2,
                            selectbackground=t['select_bg'], selectforeground=t['select_fg'],
                            insertcolor=fg, font=ui, focuscolor=accent)
            style.configure("TFrame", background=bg)
            style.configure("TLabel", background=bg, foreground=fg)
            style.configure("TLabelframe", background=bg, bordercolor=border, relief="solid")
            style.configure("TLabelframe.Label", background=bg, foreground=fg2, font=Fonts.ui(9, "bold"))

            style.configure("TButton", background=hi, foreground=fg, bordercolor=t['border_hi'],
                            lightcolor=hi, darkcolor=hi, relief="flat", padding=(12, 5))
            style.map("TButton", background=[("pressed", t['border_hi']), ("active", t['border_hi'])],
                      foreground=[("disabled", t['fg3'])])
            style.configure("Accent.TButton", background=t['button'], foreground=t['button_fg'],
                            bordercolor=t['button'], lightcolor=t['button'], darkcolor=t['button'])
            style.map("Accent.TButton", background=[("active", t['button_hover'])])

            for w in ("TCheckbutton", "TRadiobutton"):
                style.configure(w, background=bg, foreground=fg, indicatorbackground=t['entry_bg'],
                                indicatorforeground=accent, upperbordercolor=border, lowerbordercolor=border)
                style.map(w, background=[("active", bg)], indicatorbackground=[("selected", accent)],
                          indicatorforeground=[("selected", t['button_fg'])])

            for w in ("TEntry", "TCombobox", "TSpinbox"):
                style.configure(w, fieldbackground=t['entry_bg'], foreground=fg, bordercolor=t['border_hi'],
                                lightcolor=t['entry_bg'], darkcolor=t['entry_bg'], arrowcolor=fg2,
                                padding=(6, 4), insertcolor=fg)
                style.map(w, bordercolor=[("focus", accent)], lightcolor=[("focus", accent)],
                          fieldbackground=[("readonly", t['entry_bg'])],
                          foreground=[("readonly", fg)])
            style.configure("TCombobox", background=hi)
            self.option_add("*TCombobox*Listbox.background", t['bg3'])
            self.option_add("*TCombobox*Listbox.foreground", fg)
            self.option_add("*TCombobox*Listbox.selectBackground", t['select_bg'])

            style.configure("TPanedwindow", background=border)
            style.configure("Sash", background=border, sashthickness=4, gripcount=0)

            # zakładki ttk (np. w monitorze portu, AI) – płaskie, z podkreśleniem
            style.configure("TNotebook", background=bg2, borderwidth=0, tabmargins=(8, 6, 8, 0))
            style.configure("TNotebook.Tab", background=bg2, foreground=fg2, padding=(14, 7),
                            borderwidth=0, font=Fonts.ui(9, "bold"))
            style.map("TNotebook.Tab", background=[("selected", bg)], foreground=[("selected", fg)],
                      lightcolor=[("selected", accent)], bordercolor=[("selected", border)])

            # paski przewijania: cienkie, bez strzałek
            for orient in ("Vertical", "Horizontal"):
                name = f"Thin.{orient}.TScrollbar"
                style.layout(name, [(f"{orient}.Scrollbar.trough", {"sticky": "nswe", "children": [
                    (f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
                style.configure(name, troughcolor=t['editor_bg'], background=hi, bordercolor=t['editor_bg'],
                                lightcolor=hi, darkcolor=hi, arrowsize=10, width=10, gripcount=0)
                style.map(name, background=[("active", t['border_hi']), ("pressed", t['fg3'])])
            style.configure("TScrollbar", troughcolor=bg, background=hi, bordercolor=bg,
                            lightcolor=hi, darkcolor=hi, arrowcolor=fg2, gripcount=0, arrowsize=12)
            style.map("TScrollbar", background=[("active", t['border_hi'])])

            style.configure("Treeview", background=bg2, foreground=fg, fieldbackground=bg2,
                            bordercolor=bg2, lightcolor=bg2, darkcolor=bg2, rowheight=26, font=ui)
            style.map("Treeview", background=[("selected", t['select_bg'])],
                      foreground=[("selected", t['select_fg'])])
            style.configure("Treeview.Heading", background=bg3, foreground=fg2, bordercolor=border,
                            lightcolor=bg3, darkcolor=bg3, relief="flat", font=Fonts.ui(9, "bold"),
                            padding=(8, 5))
            style.map("Treeview.Heading", background=[("active", hi)])

            style.configure("TProgressbar", background=accent, troughcolor=bg3, bordercolor=bg3,
                            lightcolor=accent, darkcolor=accent, thickness=4)
            style.configure("Horizontal.TProgressbar", background=accent, troughcolor=bg3,
                            bordercolor=bg3, lightcolor=accent, darkcolor=accent)
            style.configure("TSeparator", background=border)
            style.configure("TScale", background=bg, troughcolor=bg3)
        except Exception as e:
            logger.debug(f"Style init error: {e}")

    def toggle_theme(self) -> None:
        """Przełącz graphite (ciemny) / graphite light + zapisz w settings."""
        prev = dict(self.theme)
        try:
            current = self.settings.get('theme', Theme.DEFAULT)
            new_theme = Theme.toggle(current)
            self.theme = Theme.get(new_theme)
            self.settings.set('theme', new_theme)
            self.settings.save()
        except Exception:
            swallow('main_window')

        self._apply_theme()
        self._modernize_all(prev_theme=prev)
        logger.info(f"Przełączono motyw na: {self.theme.get('name','(no-name)')}")

    def _apply_theme(self) -> None:
        """Nakłada motyw na okno, ttk i wszystkie panele."""
        self.configure(bg=self.theme['bg'])
        self._apply_tk_defaults()
        self._setup_styles()

        for fn in (self._recolor_menu, self._recolor_toolbar, self._recolor_statusbar):
            try:
                fn()
            except Exception:
                swallow('main_window')

        try:
            for w in (self.body, self.center_stack, self.sidebar):
                w.configure(bg=self.theme['bg'])
            self.hpane.configure(bg=self.theme['border'])
            self.vpane.configure(bg=self.theme['border'])
            self.header_sep.configure(bg=self.theme['border'])
            self.sidebar_title.configure(bg=self.theme['bg2'], fg=self.theme['fg3'])
            self.sidebar.configure(bg=self.theme['bg2'])
        except Exception:
            swallow('main_window')

        try:
            for frame in self.notebook.winfo_children():
                if isinstance(frame, tk.Frame):
                    frame.configure(bg=self.theme['bg'])
        except Exception:
            swallow('main_window')

        for obj_name in ("editor", "analysis", "setup_view", "loop_view", "diff_view",
                         "project_files", "build_panel", "openai_panel", "ai_panel",
                         "ai_chat_tab", "serial_monitor_tab", "rail", "bottom_panel"):
            obj = getattr(self, obj_name, None)
            if not obj:
                continue
            try:
                if hasattr(obj, "update_theme"):
                    obj.update_theme(self.theme)
            except Exception as e:
                logger.debug(f"update_theme({obj_name}) error: {e}")
        try:
            self.rail.set_icon("theme", "sun" if self.theme.get("mode") == "dark" else "moon")
        except Exception:
            swallow('main_window')

    def _recolor_menu(self) -> None:
        try:
            t = self.theme
            menu = self["menu"]
            if not menu:
                return
            menu = self.nametowidget(menu)
            opts = dict(bg=t['menu_bg'], fg=t['menu_fg'], activebackground=t['menu_sel_bg'],
                        activeforeground=t['menu_sel_fg'], relief="flat", activeborderwidth=0)
            menu.configure(**opts)
            from ui.restyle import strip_picto

            def clean(m):
                # FIX35: etykiety menu bez emoji
                end = m.index("end")
                for j in range(0 if end is None else end + 1):
                    try:
                        lbl = m.entrycget(j, "label")
                        new = strip_picto(lbl)
                        if new != lbl:
                            m.entryconfigure(j, label=new)
                    except Exception:
                        swallow('main_window')
                    try:
                        sub_name = m.entrycget(j, "menu")
                        if sub_name:
                            sub_m = self.nametowidget(sub_name)
                            sub_m.configure(**opts, selectcolor=t['accent'])
                            clean(sub_m)
                    except Exception:
                        swallow('main_window')
            clean(menu)
        except Exception:
            swallow('main_window')

    def _recolor_toolbar(self) -> None:
        try:
            self.header.update_theme(self.theme)
        except Exception:
            swallow('main_window')

    def _recolor_statusbar(self) -> None:
        try:
            self.statusbar.update_theme(self.theme)
        except Exception:
            swallow('main_window')

    def _modern_skip(self):
        bp = getattr(self, "bottom_panel", None)
        return [getattr(self, n, None) for n in ("header", "rail", "statusbar", "editor",
                                                  "project_files")] + [getattr(bp, "tabbar", None)]

    def _modernize_all(self, prev_theme=None) -> None:
        try:
            from ui.restyle import modernize
            modernize(self, self.theme, skip=self._modern_skip(), prev_theme=prev_theme)
        except Exception as e:
            logger.debug(f"modernize: {e}")

    def _modernize_toplevel(self, e=None) -> None:
        w = getattr(e, "widget", None)
        if w is None or getattr(w, "_modernized", False) or w is self:
            return
        try:
            from ui.restyle import modernize
            w._modernized = True
            modernize(w, self.theme)
        except Exception:
            swallow('main_window')

    def _ui_font(self, size=10, weight="normal"):
        from ui.theme import Fonts
        return Fonts.ui(size, weight)
