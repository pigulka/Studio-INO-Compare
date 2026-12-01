# -*- coding: utf-8 -*-
"""
Nowy układ okna (FIX35).

  ┌──────────────── HeaderBar: projekt · płytka/port · Sprawdź Kompiluj [Wgraj] ─┐
  │Rail│ Sidebar (pliki) │  widok centralny (edytor / porównanie / AI …)  │ Analiza │
  │    │                 ├────────────────────────────────────────────────┤         │
  │    │                 │  BottomPanel: Kompilacja | Monitor portu       │         │
  └──────────────────────────── StatusBar: tryb · plik · Ln/Kol · format ────────┘

ViewRouter zachowuje dawne API ttk.Notebook (select(4), index('end'),
tab(i, 'text') …), więc logika kompilacji, AI i testy działają bez zmian.
"""
from __future__ import annotations

from core.safe import swallow
import tkinter as tk
from typing import Callable, Dict, List, Optional

from ui.theme import Fonts
from ui.widgets.icons import IconButton, draw_icon


# ---------------------------------------------------------------------------
#  Router widoków (zgodność z dawnym self.notebook)
# ---------------------------------------------------------------------------

class _View:
    def __init__(self, key, title, label, icon, area, frame):
        self.key, self.title, self.label, self.icon = key, title, label, icon
        self.area, self.frame = area, frame


class ViewRouter:
    """
    Rejestr widoków z API zgodnym z ttk.Notebook używanym w starym kodzie.
    area="center" → widok w środkowej części okna, area="bottom" → dolny panel.
    Kolejność dodawania = dawne indeksy zakładek (0 Edytor, 4 Kompilacja …).
    """

    def __init__(self, show_center: Callable[[str], None], show_bottom: Callable[[str], None]):
        self._views: List[_View] = []
        self._show_center = show_center
        self._show_bottom = show_bottom
        self.current_center: Optional[str] = None
        self._listeners: List[Callable] = []

    # rejestracja
    def add_view(self, key, frame, title, label, icon, area="center") -> None:
        self._views.append(_View(key, title, label, icon, area, frame))

    def views(self, area: Optional[str] = None) -> List[_View]:
        return [v for v in self._views if area is None or v.area == area]

    def get(self, key: str) -> Optional[_View]:
        for v in self._views:
            if v.key == key:
                return v
        return None

    # rozpoznawanie argumentu w stylu Notebook
    def _resolve(self, arg) -> Optional[_View]:
        if isinstance(arg, int):
            return self._views[arg] if 0 <= arg < len(self._views) else None
        if isinstance(arg, str):
            if arg == "current":
                return self.get(self.current_center) if self.current_center else None
            for v in self._views:
                if arg in (v.key, v.title, v.label) or str(v.frame) == arg:
                    return v
            return None
        # widget: ramka widoku albo widget wewnątrz niej
        w = arg
        while w is not None:
            for v in self._views:
                if v.frame is w:
                    return v
            w = getattr(w, "master", None)
        return None

    # API Notebook ----------------------------------------------------
    def select(self, arg=None):
        if arg is None:
            v = self.get(self.current_center) if self.current_center else None
            return str(v.frame) if v else ""
        v = self._resolve(arg)
        if v is None:
            return None
        if v.area == "bottom":
            self._show_bottom(v.key)
        else:
            self._show_center(v.key)
        return None

    def index(self, arg):
        if arg == "end":
            return len(self._views)
        v = self._resolve(arg)
        return self._views.index(v) if v else -1

    def tab(self, arg, option=None):
        v = self._resolve(arg)
        if v is None:
            return None
        info = {"text": v.title}
        return info.get(option) if option else info

    def tabs(self):
        return [str(v.frame) for v in self._views]

    def winfo_children(self):
        return [v.frame for v in self._views]

    def bind(self, sequence, func=None, add=None):
        if sequence == "<<NotebookTabChanged>>" and callable(func):
            self._listeners.append(func)

    def _notify(self) -> None:
        for cb in list(self._listeners):
            try:
                cb(None)
            except Exception:
                swallow('layout')


# ---------------------------------------------------------------------------
#  Pasek nagłówka
# ---------------------------------------------------------------------------

class HeaderBar(tk.Frame):
    def __init__(self, master, theme, *, on_board, actions: List[tuple]):
        """actions: [(klucz, ikona, tekst, komenda, wariant), ...]"""
        super().__init__(master, bg=theme["bg3"], highlightthickness=0)
        self.theme = theme
        self.buttons: Dict[str, IconButton] = {}

        left = tk.Frame(self, bg=theme["bg3"])
        left.pack(side="left", fill="y", padx=(12, 8), pady=8)

        self.logo = tk.Canvas(left, width=30, height=30, highlightthickness=0, bg=theme["bg3"])
        self.logo.pack(side="left")
        self._draw_logo()

        names = tk.Frame(left, bg=theme["bg3"])
        names.pack(side="left", padx=(10, 0))
        self.app_lbl = tk.Label(names, text="StudioINOcompare", bg=theme["bg3"], fg=theme["fg"],
                                font=Fonts.ui(10, "bold"), anchor="w")
        self.app_lbl.pack(anchor="w")
        self.crumb_lbl = tk.Label(names, text="Brak otwartego projektu", bg=theme["bg3"], fg=theme["fg2"],
                                  font=Fonts.ui(9), anchor="w")
        self.crumb_lbl.pack(anchor="w")

        right = tk.Frame(self, bg=theme["bg3"])
        right.pack(side="right", fill="y", padx=(8, 12), pady=8)
        for key, icon, text, cmd, variant in actions:
            b = IconButton(right, icon, cmd, theme=theme, text=text, size=34, icon_size=16,
                           variant=variant, font=Fonts.ui(9, "bold"), tooltip=text or key)
            b.pack(side="left", padx=3)
            self.buttons[key] = b

        # płytka / port – klikalna „pigułka”
        self.board_btn = tk.Frame(self, bg=theme["surface_hi"], highlightthickness=1,
                                  highlightbackground=theme["border_hi"], cursor="hand2")
        self.board_btn.pack(side="right", pady=9)
        self.board_icon = tk.Canvas(self.board_btn, width=18, height=18, highlightthickness=0,
                                    bg=theme["surface_hi"])
        self.board_icon.pack(side="left", padx=(10, 6), pady=6)
        self.board_lbl = tk.Label(self.board_btn, text="", bg=theme["surface_hi"], fg=theme["fg"],
                                  font=Fonts.ui(9, "bold"))
        self.board_lbl.pack(side="left")
        self.fqbn_lbl = tk.Label(self.board_btn, text="", bg=theme["surface_hi"], fg=theme["fg2"],
                                 font=Fonts.ui(9))
        self.fqbn_lbl.pack(side="left", padx=(6, 0))
        self.port_dot = tk.Canvas(self.board_btn, width=10, height=10, highlightthickness=0,
                                  bg=theme["surface_hi"])
        self.port_dot.pack(side="left", padx=(12, 4))
        self.port_lbl = tk.Label(self.board_btn, text="", bg=theme["surface_hi"], fg=theme["fg"],
                                 font=Fonts.ui(9))
        self.port_lbl.pack(side="left", padx=(0, 12))
        for w in (self.board_btn, self.board_icon, self.board_lbl, self.fqbn_lbl, self.port_dot, self.port_lbl):
            w.bind("<Button-1>", lambda e: on_board())
        self._port_ok = False
        self._draw_board_icon()

    def _draw_logo(self):
        c = self.logo
        c.delete("all")
        c.configure(bg=self.theme["bg3"])
        r, w = 7, 30
        pts = [r, 0, w - r, 0, w, 0, w, r, w, w - r, w, w, w - r, w, r, w, 0, w, 0, w - r, 0, r, 0, 0]
        c.create_polygon(pts, smooth=True, fill=self.theme["button"], outline="")
        draw_icon(c, "logo", 18, "#FFFFFF", ox=6, oy=6, width=2.2)

    def _draw_board_icon(self):
        self.board_icon.delete("all")
        draw_icon(self.board_icon, "cpu", 18, self.theme["fg2"])
        self.port_dot.delete("all")
        col = self.theme["success"] if self._port_ok else self.theme["fg3"]
        self.port_dot.create_oval(1, 1, 9, 9, fill=col, outline="")

    def set_project(self, project: str, file: str = "") -> None:
        text = project if not file else f"{project}  ›  {file}"
        self.crumb_lbl.config(text=text or "Brak otwartego projektu")

    def set_board(self, name: str, fqbn: str, port: str = "") -> None:
        self.board_lbl.config(text=name or "Wybierz płytkę")
        self.fqbn_lbl.config(text=fqbn or "")
        self._port_ok = bool(port)
        self.port_lbl.config(text=port or "brak portu")
        self._draw_board_icon()

    def update_theme(self, theme) -> None:
        self.theme = theme
        t = theme
        for w in (self, self.app_lbl.master, self.app_lbl.master.master):
            try:
                w.configure(bg=t["bg3"])
            except Exception:
                swallow('layout')
        for w in self.winfo_children():
            if isinstance(w, tk.Frame) and w is not self.board_btn:
                w.configure(bg=t["bg3"])
        self.app_lbl.configure(bg=t["bg3"], fg=t["fg"])
        self.crumb_lbl.configure(bg=t["bg3"], fg=t["fg2"])
        self.board_btn.configure(bg=t["surface_hi"], highlightbackground=t["border_hi"])
        for w in (self.board_icon, self.port_dot):
            w.configure(bg=t["surface_hi"])
        self.board_lbl.configure(bg=t["surface_hi"], fg=t["fg"])
        self.fqbn_lbl.configure(bg=t["surface_hi"], fg=t["fg2"])
        self.port_lbl.configure(bg=t["surface_hi"], fg=t["fg"])
        self._draw_logo()
        self._draw_board_icon()
        for b in self.buttons.values():
            b.update_theme(t)


# ---------------------------------------------------------------------------
#  Pasek aktywności (lewa krawędź)
# ---------------------------------------------------------------------------

class ActivityRail(tk.Frame):
    def __init__(self, master, theme, items: List[tuple], bottom_items: List[tuple]):
        """items: [(klucz, ikona, podpowiedź, komenda), ...]"""
        super().__init__(master, bg=theme["bg"], width=52, highlightthickness=0)
        self.theme = theme
        self.buttons: Dict[str, IconButton] = {}
        self.pack_propagate(False)
        for key, icon, tip, cmd in items:
            self._add(key, icon, tip, cmd, side="top")
        for key, icon, tip, cmd in reversed(bottom_items):
            self._add(key, icon, tip, cmd, side="bottom")
        self.sep = tk.Frame(self, bg=theme["border"], width=1)
        self.sep.place(relx=1.0, rely=0, relheight=1.0, anchor="ne")

    def _add(self, key, icon, tip, cmd, side):
        b = IconButton(self, icon, cmd, theme=self.theme, size=40, icon_size=20,
                       tooltip=tip, active_indicator="left")
        b.pack(side=side, pady=3, padx=6)
        self.buttons[key] = b

    def set_active(self, key: str) -> None:
        for k, b in self.buttons.items():
            b.set_active(k == key)

    def set_icon(self, key: str, icon: str) -> None:
        b = self.buttons.get(key)
        if b:
            b.icon = icon
            b.redraw()

    def update_theme(self, theme) -> None:
        self.theme = theme
        self.configure(bg=theme["bg"])
        self.sep.configure(bg=theme["border"])
        for b in self.buttons.values():
            b.update_theme(theme)


# ---------------------------------------------------------------------------
#  Dolny panel z zakładkami
# ---------------------------------------------------------------------------

class BottomPanel(tk.Frame):
    def __init__(self, master, theme, on_toggle: Optional[Callable] = None):
        super().__init__(master, bg=theme["bg2"], highlightthickness=0)
        self.theme = theme
        self.on_toggle = on_toggle
        self.tabbar = tk.Frame(self, bg=theme["bg2"], height=34)
        self.tabbar.pack(fill="x")
        self.tabbar.pack_propagate(False)
        self.sep = tk.Frame(self, bg=theme["border"], height=1)
        self.sep.pack(fill="x")
        self.body = tk.Frame(self, bg=theme["bg"])
        self.body.pack(fill="both", expand=True)
        self.tabs: Dict[str, tk.Label] = {}
        self.frames: Dict[str, tk.Frame] = {}
        self.current: Optional[str] = None
        self.collapse_btn = IconButton(self.tabbar, "chevron_down", self._toggle, theme=theme,
                                       size=28, icon_size=16, tooltip="Zwiń / rozwiń panel")
        self.collapse_btn.pack(side="right", padx=6, pady=3)

    def add(self, key: str, label: str) -> tk.Frame:
        f = tk.Frame(self.body, bg=self.theme["bg"])
        self.frames[key] = f
        lbl = tk.Label(self.tabbar, text=label, bg=self.theme["bg2"], fg=self.theme["fg2"],
                       font=Fonts.ui(9, "bold"), padx=12, cursor="hand2", takefocus=1)
        lbl.pack(side="left", fill="y")
        lbl.bind("<Button-1>", lambda e, k=key: self.show(k))
        lbl.bind("<Return>", lambda e, k=key: self.show(k))
        self.tabs[key] = lbl
        if self.current is None:
            self.show(key)
        return f

    def show(self, key: str) -> None:
        if key not in self.frames:
            return
        for k, f in self.frames.items():
            if k != key:
                f.pack_forget()
        self.frames[key].pack(fill="both", expand=True)
        self.current = key
        self._style_tabs()

    def _style_tabs(self):
        for k, lbl in self.tabs.items():
            sel = k == self.current
            lbl.configure(bg=self.theme["bg2"], fg=self.theme["fg"] if sel else self.theme["fg2"],
                          relief="flat")
            # podkreślenie aktywnej zakładki
            for ch in lbl.place_slaves():
                ch.destroy()
            if sel:
                bar = tk.Frame(lbl, bg=self.theme["accent"], height=2)
                bar.place(relx=0, rely=1.0, relwidth=1.0, anchor="sw")

    def _toggle(self):
        if callable(self.on_toggle):
            self.on_toggle()

    def update_theme(self, theme) -> None:
        self.theme = theme
        self.configure(bg=theme["bg2"])
        self.tabbar.configure(bg=theme["bg2"])
        self.sep.configure(bg=theme["border"])
        self.body.configure(bg=theme["bg"])
        for f in self.frames.values():
            f.configure(bg=theme["bg"])
        self.collapse_btn.update_theme(theme)
        self._style_tabs()


# ---------------------------------------------------------------------------
#  Pasek stanu
# ---------------------------------------------------------------------------

class StatusBar(tk.Frame):
    """Pasek stanu. W trybie edycji cały pasek przyjmuje kolor edit_mode."""

    def __init__(self, master, theme):
        super().__init__(master, bg=theme["status_bg"], height=26, highlightthickness=0)
        self.theme = theme
        self.editing = False
        self.pack_propagate(False)
        self.labels: List[tk.Label] = []

        def lbl(side="left", bold=False, cursor=""):
            w = tk.Label(self, text="", font=Fonts.ui(9, "bold" if bold else "normal"),
                         padx=8, cursor=cursor)
            w.pack(side=side, fill="y")
            self.labels.append(w)
            return w

        self.mode_lbl = lbl(bold=True)
        self.file_lbl = lbl()
        self.valid_lbl = lbl()
        self.validate_lbl = lbl(cursor="hand2")
        self.validate_lbl.config(text="Walidacja")
        self.status_lbl = lbl(side="right")
        self.board_lbl = lbl(side="right")
        self.newline_lbl = lbl(side="right")
        self.encoding_lbl = lbl(side="right")
        self.pos_lbl = lbl(side="right")
        self._recolor()

    def set_mode(self, editing: bool) -> None:
        self.editing = bool(editing)
        self.mode_lbl.config(text="EDYCJA" if editing else "PODGLĄD")
        self._recolor()

    def set_format(self, encoding: str, newline: str) -> None:
        enc = (encoding or "utf-8").upper().replace("CP", "CP-")
        self.encoding_lbl.config(text=enc)
        self.newline_lbl.config(text="CRLF" if newline == "\r\n" else "LF")

    def _recolor(self):
        t = self.theme
        if self.editing:
            bg, fg = t["edit_mode"], t["edit_mode_fg"]
        else:
            bg, fg = t["status_bg"], t["status_fg"]
        self.configure(bg=bg)
        for w in self.labels:
            w.configure(bg=bg, fg=fg)

    def update_theme(self, theme) -> None:
        self.theme = theme
        self._recolor()
