# -*- coding: utf-8 -*-
"""
Ikony wektorowe rysowane na tk.Canvas (FIX35).

Zastępują emoji w pasku narzędzi/aktywności: ostre w każdej skali,
w kolorach motywu, bez zależności od czcionek z emoji.
Każda ikona jest opisana w siatce 24×24 (jak w makiecie) i skalowana.
"""
from __future__ import annotations

from core.safe import swallow
import math
import tkinter as tk
from typing import Callable, Dict, Optional


def _p(points, s, ox, oy):
    return [ox + v * s if i % 2 == 0 else oy + v * s for i, v in enumerate(points)]


class _Pen:
    def __init__(self, cv: tk.Canvas, size: int, color: str, width: float = 1.8, ox: float = 0, oy: float = 0):
        self.cv, self.s, self.c = cv, size / 24.0, color
        self.w = max(1.0, width * self.s)
        self.ox, self.oy = ox, oy

    def line(self, *pts, smooth=False):
        self.cv.create_line(*_p(pts, self.s, self.ox, self.oy), fill=self.c, width=self.w,
                            capstyle="round", joinstyle="round", smooth=smooth, tags="icon")

    def poly(self, *pts):
        self.line(*(list(pts) + list(pts[:2])))

    def rect(self, x, y, w, h, r=2):
        # zaokrąglony prostokąt jako wielokąt
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, 90), (x + r, y + r, 180)):
            for k in range(0, 91, 30):
                a = math.radians(a0 + k)
                pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
        self.poly(*pts)

    def circle(self, cx, cy, r, fill=False):
        x0, y0, x1, y1 = _p((cx - r, cy - r, cx + r, cy + r), self.s, self.ox, self.oy)
        self.cv.create_oval(x0, y0, x1, y1, outline=self.c, width=self.w,
                            fill=self.c if fill else "", tags="icon")

    def arc(self, cx, cy, r, start, extent):
        x0, y0, x1, y1 = _p((cx - r, cy - r, cx + r, cy + r), self.s, self.ox, self.oy)
        self.cv.create_arc(x0, y0, x1, y1, start=start, extent=extent, style="arc",
                           outline=self.c, width=self.w, tags="icon")


def _file(p):
    p.line(14, 3, 7, 3, 5, 5, 5, 19, 7, 21, 17, 21, 19, 19, 19, 8, 14, 3)
    p.line(14, 3, 14, 8, 19, 8)


def _search(p):
    p.circle(11, 11, 6)
    p.line(20, 20, 15.5, 15.5)


def _compare(p):
    p.rect(3, 4, 7, 16, 1.5)
    p.rect(14, 4, 7, 16, 1.5)


def _setup(p):  # włącznik – setup()
    p.arc(12, 13, 7.5, 125, 290)
    p.line(12, 3, 12, 12)


def _loop(p):  # strzałki w kółku – loop()
    p.arc(12, 12, 7.5, 30, 150)
    p.arc(12, 12, 7.5, 210, 150)
    p.line(19.5, 5, 19.2, 9.5, 14.8, 9.2)
    p.line(4.5, 19, 4.8, 14.5, 9.2, 14.8)


def _chat(p):
    p.line(4, 6, 6, 4, 18, 4, 20, 6, 20, 14, 18, 16, 10, 16, 5, 20, 6, 16, 6, 16, 4, 14, 4, 6)


def _cloud(p):
    p.arc(9, 13, 4.5, 90, 180)
    p.arc(14, 10, 5.5, 0, 180)
    p.arc(18.5, 14, 3.5, -90, 180)
    p.line(9, 17.5, 18.5, 17.5)


def _cpu(p):
    p.rect(6, 6, 12, 12, 2)
    for v in (9, 15):
        p.line(v, 2, v, 6)
        p.line(v, 18, v, 22)
        p.line(2, v, 6, v)
        p.line(18, v, 22, v)


def _terminal(p):
    p.rect(3, 4, 18, 14, 2)
    p.line(7, 9, 10, 11, 7, 13)
    p.line(12, 13, 16, 13)
    p.line(8, 21, 16, 21)


def _check(p):
    p.line(5, 12, 10, 17, 20, 7)


def _wrench(p):
    p.line(14.7, 6.3, 12, 5.6, 9.3, 7, 8.7, 10, 9.3, 11.7, 3, 18, 6, 21, 12.3, 14.7,
           14, 15.3, 17, 14.7, 18.4, 12, 17.7, 9.3, 15.2, 11.8, 12.8, 11.2, 12.2, 8.8, 14.7, 6.3)


def _upload(p):
    p.line(12, 19, 12, 5)
    p.line(6, 11, 12, 5, 18, 11)


def _lock(p):
    p.rect(5, 11, 14, 9, 2)
    p.line(8, 11, 8, 8)
    p.arc(12, 8, 4, 0, 180)
    p.line(16, 8, 16, 11)


def _pencil(p):
    p.line(4, 20, 8, 20, 19, 9, 15, 5, 4, 16, 4, 20)
    p.line(13, 7, 17, 11)


def _sun(p):
    p.circle(12, 12, 4)
    for k in range(8):
        a = math.radians(k * 45)
        p.line(12 + 7 * math.cos(a), 12 + 7 * math.sin(a), 12 + 9 * math.cos(a), 12 + 9 * math.sin(a))


def _moon(p):
    p.arc(12, 12, 8, 60, 260)
    p.arc(16, 9, 6.2, 150, 190)


def _panel_bottom(p):
    p.rect(3, 4, 18, 16, 2)
    p.line(3, 14, 21, 14)


def _panel_left(p):
    p.rect(3, 4, 18, 16, 2)
    p.line(9, 4, 9, 20)


def _panel_right(p):
    p.rect(3, 4, 18, 16, 2)
    p.line(15, 4, 15, 20)


def _save(p):
    p.line(5, 4, 16, 4, 20, 8, 20, 20, 4, 20, 4, 5, 5, 4)
    p.line(8, 4, 8, 9, 15, 9, 15, 4)
    p.rect(8, 13, 8, 7, 1)


def _folder(p):
    p.line(3, 7, 3, 19, 21, 19, 21, 9, 12, 9, 10, 6, 4, 6, 3, 7)


def _plus(p):
    p.line(12, 5, 12, 19)
    p.line(5, 12, 19, 12)


def _close(p):
    p.line(7, 7, 17, 17)
    p.line(17, 7, 7, 17)


def _chevron_down(p):
    p.line(7, 10, 12, 15, 17, 10)


def _chart(p):
    p.line(4, 20, 4, 10)
    p.line(10, 20, 10, 4)
    p.line(16, 20, 16, 13)
    p.line(22, 20, 2, 20)


def _logo(p):
    p.line(8, 9, 4, 12, 8, 15)
    p.line(16, 9, 20, 12, 16, 15)
    p.line(13, 6, 11, 18)


ICONS: Dict[str, Callable] = {
    "file": _file, "search": _search, "compare": _compare, "setup": _setup, "loop": _loop,
    "chat": _chat, "cloud": _cloud, "cpu": _cpu, "terminal": _terminal, "check": _check,
    "wrench": _wrench, "upload": _upload, "lock": _lock, "pencil": _pencil, "sun": _sun,
    "moon": _moon, "panel_bottom": _panel_bottom, "panel_left": _panel_left,
    "panel_right": _panel_right, "save": _save, "folder": _folder, "plus": _plus,
    "close": _close, "chevron_down": _chevron_down, "chart": _chart, "logo": _logo,
}


def draw_icon(cv: tk.Canvas, name: str, size: int, color: str, ox: float = 0, oy: float = 0,
              width: float = 1.8) -> None:
    fn = ICONS.get(name)
    if fn is None:
        return
    fn(_Pen(cv, size, color, width=width, ox=ox, oy=oy))


class IconButton(tk.Canvas):
    """
    Płaski przycisk z ikoną (i opcjonalnym tekstem), z podświetleniem
    po najechaniu, stanem „aktywny” i obsługą klawiatury (Enter/Spacja).
    """

    def __init__(self, master, icon: str, command: Optional[Callable] = None, *,
                 theme: Dict[str, str], text: str = "", size: int = 34, icon_size: int = 18,
                 variant: str = "ghost", font=None, tooltip: str = "", padx: int = 12,
                 active_indicator: str = ""):
        self.theme = theme
        self.icon, self.text, self.command = icon, text, command
        self.variant, self.size, self.icon_size = variant, size, icon_size
        self.font = font
        self.padx = padx
        self.active = False
        self.active_indicator = active_indicator  # "left" | "bottom" | ""
        self._hover = False
        self._enabled = True
        width = size if not text else self._measure_width()
        super().__init__(master, width=width, height=size, highlightthickness=0, bd=0,
                         bg=self._parent_bg(), cursor="hand2", takefocus=1)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Return>", self._click)
        self.bind("<space>", self._click)
        self.bind("<FocusIn>", lambda e: self.redraw())
        self.bind("<FocusOut>", lambda e: self.redraw())
        self.tooltip_text = tooltip or text
        self.redraw()

    # -- wygląd -------------------------------------------------------
    def _parent_bg(self) -> str:
        try:
            return self.master.cget("bg")
        except Exception:
            return self.theme.get("bg", "#0E1116")

    def _measure_width(self) -> int:
        try:
            import tkinter.font as tkf
            f = tkf.Font(font=self.font) if self.font else tkf.nametofont("TkDefaultFont")
            tw = f.measure(self.text)
        except Exception:
            tw = 7 * len(self.text)
        return self.padx + self.icon_size + 7 + tw + self.padx

    def _colors(self):
        t = self.theme
        if not self._enabled:
            return t.get("bg2"), t.get("fg3", "#6B7783"), t.get("border")
        if self.variant == "primary":
            bg = t.get("button_hover") if self._hover else t.get("button")
            return bg, t.get("button_fg", "#FFFFFF"), bg
        if self.variant == "outline":
            bg = t.get("surface_hi") if self._hover else self._parent_bg()
            return bg, t.get("fg"), t.get("border_hi", t.get("border"))
        # ghost
        if self.active:
            return t.get("surface_hi"), t.get("fg"), None
        bg = t.get("surface_hi") if self._hover else self._parent_bg()
        return bg, (t.get("fg") if self._hover else t.get("fg2")), None

    def redraw(self) -> None:
        self.delete("all")
        bg, fg, border = self._colors()
        w = int(self.cget("width"))
        h = int(self.cget("height"))
        self.configure(bg=self._parent_bg())
        r = 8
        self._round_rect(1, 1, w - 1, h - 1, r, fill=bg, outline=border or bg)
        if self.active and self.active_indicator == "left":
            self.create_line(1, 8, 1, h - 8, fill=self.theme.get("accent"), width=3, capstyle="round")
        if self.active and self.active_indicator == "bottom":
            self.create_line(8, h - 1, w - 8, h - 1, fill=self.theme.get("accent"), width=2)
        if self.text:
            ix = self.padx
        else:
            ix = (w - self.icon_size) / 2
        iy = (h - self.icon_size) / 2
        draw_icon(self, self.icon, self.icon_size, fg, ox=ix, oy=iy)
        if self.text:
            self.create_text(ix + self.icon_size + 7, h / 2, text=self.text, anchor="w",
                             fill=fg, font=self.font)
        if self.focus_displayof() is self:
            self._round_rect(2, 2, w - 2, h - 2, r, fill="", outline=self.theme.get("accent"))

    def _round_rect(self, x0, y0, x1, y1, r, **kw):
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
               x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.create_polygon(pts, smooth=True, **kw)

    # -- zachowanie ---------------------------------------------------
    def _set_hover(self, v: bool) -> None:
        self._hover = v and self._enabled
        self.redraw()
        if v and self.tooltip_text:
            Tooltip.schedule(self, self.tooltip_text)
        else:
            Tooltip.hide()

    def _click(self, e=None):
        if self._enabled and callable(self.command):
            Tooltip.hide()
            self.command()
        return "break"

    def set_active(self, active: bool) -> None:
        self.active = bool(active)
        self.redraw()

    def configure_state(self, state: str) -> None:
        self._enabled = state != "disabled"
        self.configure(cursor="hand2" if self._enabled else "arrow")
        self.redraw()

    # zgodność z kodem, który robi button.configure(state=...)
    def configure(self, cnf=None, **kw):
        if "state" in kw:
            self.configure_state(kw.pop("state"))
            if not kw and not cnf:
                return None
        return super().configure(cnf, **kw)

    config = configure

    def set_text(self, text: str) -> None:
        self.text = text
        super().configure(width=self._measure_width())
        self.redraw()

    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        self.redraw()


class Tooltip:
    """Jedna współdzielona etykieta podpowiedzi (z opóźnieniem)."""
    _win: Optional[tk.Toplevel] = None
    _job = None
    _widget = None

    @classmethod
    def schedule(cls, widget, text: str, delay: int = 450) -> None:
        cls.hide()
        cls._widget = widget
        try:
            cls._job = widget.after(delay, lambda: cls._show(widget, text))
        except Exception:
            swallow('icons')

    @classmethod
    def _show(cls, widget, text: str) -> None:
        try:
            theme = getattr(widget, "theme", {}) or {}
            x = widget.winfo_rootx() + widget.winfo_width() // 2
            y = widget.winfo_rooty() + widget.winfo_height() + 6
            win = tk.Toplevel(widget)
            win.wm_overrideredirect(True)
            win.configure(bg=theme.get("border_hi", "#2E3946"))
            lbl = tk.Label(win, text=text, bg=theme.get("bg3", "#151A21"), fg=theme.get("fg", "#E6EDF3"),
                           padx=8, pady=4, font=getattr(widget, "font", None))
            lbl.pack(padx=1, pady=1)
            win.update_idletasks()
            win.wm_geometry(f"+{max(0, x - win.winfo_width() // 2)}+{y}")
            cls._win = win
        except Exception:
            cls._win = None

    @classmethod
    def hide(cls) -> None:
        try:
            if cls._job is not None and cls._widget is not None:
                cls._widget.after_cancel(cls._job)
        except Exception:
            swallow('icons')
        cls._job = None
        try:
            if cls._win is not None:
                cls._win.destroy()
        except Exception:
            swallow('icons')
        cls._win = None
