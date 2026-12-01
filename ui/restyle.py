# -*- coding: utf-8 -*-
"""
Ujednolicenie wyglądu klasycznych widżetów Tk (FIX35).

Starsze panele (monitor portu, AI, dialogi) budują przyciski i ramki ręcznie,
z emoji i kolorami w stylu VS Code. Zamiast przepisywać każdy z nich,
po zbudowaniu okna przechodzimy po drzewie widżetów i nakładamy wspólny styl:
płaskie przyciski, ramki bez wypukłych obramowań, etykiety bez emoji
na początku, czcionki interfejsu i kolory motywu graphite.

Nie zmienia zachowania – tylko wygląd.
"""
from __future__ import annotations

from core.safe import swallow
import re
import tkinter as tk
from typing import Dict

from ui.theme import Fonts

# Emoji / piktogramy na początku tekstu („🔌 Połącz” → „Połącz”)
_LEADING_PICTO = re.compile(
    "^(?:[\U0001F000-\U0001FAFF☀-➿⬀-⯿←-⇿⌀-⏿"
    "■-◿️‍]+\\s*)+"
)

# Stare kolory (VS Code / poprzednie motywy) → klucze motywu graphite
_COLOR_MAP = {
    "#1e1e1e": "bg", "#252526": "bg3", "#2d2d30": "bg3", "#333333": "surface_hi",
    "#3c3c3c": "border", "#404040": "surface_hi", "#444444": "surface_hi", "#1b1b1b": "bg2",
    "#d4d4d4": "fg", "#cccccc": "fg", "#007acc": "button", "#0e639c": "button",
    "#0b0f14": "bg", "#0f1620": "bg2", "#121b26": "bg3", "#233244": "border",
    "#0a1220": "bg", "#0f1b2e": "bg2", "#13233a": "bg3", "#263b5a": "border",
    "#4ea1ff": "accent", "#3aa0ff": "accent", "#1b5ea8": "button", "#1f6fbf": "button",
    "#d7e1ee": "fg", "#d6e2ff": "fg", "#8aa0b8": "fg2", "#89a1c9": "fg2",
}

_PRIMARY_KEYS = ("button", "accent")


def strip_picto(text: str) -> str:
    if not isinstance(text, str) or not text:
        return text
    out = _LEADING_PICTO.sub("", text)
    return out if out.strip() else text


_EXTRA_MAP: Dict[str, str] = {}


def _map_color(value: str, theme: Dict[str, str]) -> str:
    if not isinstance(value, str):
        return value
    v = value.lower()
    key = _EXTRA_MAP.get(v) or _COLOR_MAP.get(v)
    return theme.get(key, value) if key else value


def _saturation(color: str) -> float:
    try:
        c = color.lstrip("#")
        if len(c) != 6:
            return 0.0
        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
        mx, mn = max(r, g, b), min(r, g, b)
        return 0.0 if mx == 0 else (mx - mn) / mx
    except Exception:
        return 0.0


def _is_primary(bg: str, theme: Dict[str, str]) -> bool:
    bg = (bg or "").lower()
    return any(bg == (theme.get(k) or "").lower() for k in _PRIMARY_KEYS) or bg in ("#007acc", "#0e639c")


def modernize(root: tk.Misc, theme: Dict[str, str], skip=(), prev_theme: Dict[str, str] = None) -> None:
    """Przechodzi po drzewie widżetów i nakłada styl graphite.
    prev_theme: poprzedni motyw – jego kolory też są przemapowywane (przełączanie jasny/ciemny)."""
    _EXTRA_MAP.clear()
    if prev_theme:
        for k, v in prev_theme.items():
            if isinstance(v, str) and v.startswith("#") and k in theme:
                _EXTRA_MAP.setdefault(v.lower(), k)
    skip_ids = {str(w) for w in skip if w is not None}
    stack = [root]
    while stack:
        w = stack.pop()
        if str(w) in skip_ids:
            continue
        try:
            _style_widget(w, theme)
        except Exception:
            swallow('restyle')
        try:
            stack.extend(w.winfo_children())
        except Exception:
            swallow('restyle')


def _style_widget(w, t: Dict[str, str]) -> None:
    cls = w.winfo_class()
    if cls == "Button":
        cur_bg = w.cget("bg")
        primary = _is_primary(cur_bg, t)
        semantic = (not primary) and _saturation(cur_bg) > 0.35  # np. zielony „Połącz”, czerwony „Rozłącz”
        if semantic:
            bg, fg = cur_bg, w.cget("fg")
        else:
            bg = t["button"] if primary else t["surface_hi"]
            fg = t["button_fg"] if primary else t["fg"]
        w.configure(relief="flat", bd=0, highlightthickness=0, bg=bg, fg=fg,
                    activebackground=t["button_hover"] if primary else (bg if semantic else t["border_hi"]),
                    activeforeground=fg, disabledforeground=t["fg3"], cursor="hand2",
                    font=Fonts.ui(9, "bold" if primary else "normal"), padx=10, pady=4,
                    text=strip_picto(w.cget("text")))
    elif cls == "Label":
        if not w.cget("image"):
            txt = w.cget("text")
            new = strip_picto(txt)
            if new != txt:
                w.configure(text=new)
        w.configure(bg=_map_color(w.cget("bg"), t), fg=_map_color(w.cget("fg"), t))
        f = str(w.cget("font"))
        if "Segoe UI" in f or "Arial" in f or f in ("TkDefaultFont", ""):
            size = 9
            m = re.search(r"\b(\d{1,2})\b", f)
            if m:
                size = int(m.group(1))
            w.configure(font=Fonts.ui(size, "bold" if "bold" in f else "normal"))
    elif cls in ("Frame", "Toplevel"):
        w.configure(bg=_map_color(w.cget("bg"), t))
        if cls == "Frame" and str(w.cget("relief")) in ("raised", "sunken", "groove", "ridge"):
            w.configure(relief="flat")
    elif cls == "Labelframe":
        w.configure(relief="solid", bd=1, bg=_map_color(w.cget("bg"), t), fg=t["fg2"],
                    highlightthickness=0, font=Fonts.ui(9, "bold"),
                    text=strip_picto(w.cget("text")))
        try:
            w.configure(highlightbackground=t["border"])
        except Exception:
            swallow('restyle')
    elif cls in ("Checkbutton", "Radiobutton"):
        w.configure(bg=_map_color(w.cget("bg"), t), fg=_map_color(w.cget("fg"), t),
                    activebackground=_map_color(w.cget("bg"), t), activeforeground=t["fg"],
                    selectcolor=t["bg3"], highlightthickness=0, bd=0,
                    text=strip_picto(w.cget("text")), font=Fonts.ui(9))
    elif cls == "Entry":
        w.configure(relief="flat", bd=0, bg=t["entry_bg"], fg=t["fg"], insertbackground=t["fg"],
                    highlightthickness=1, highlightbackground=t["border_hi"], highlightcolor=t["accent"],
                    disabledbackground=t["bg3"], readonlybackground=t["bg3"])
    elif cls == "Text":
        w.configure(relief="flat", bd=0, highlightthickness=0,
                    bg=_map_color(w.cget("bg"), t), fg=_map_color(w.cget("fg"), t),
                    insertbackground=t["fg"], selectbackground=t["select_bg"],
                    selectforeground=t["select_fg"])
    elif cls == "Listbox":
        w.configure(relief="flat", bd=0, highlightthickness=0, bg=_map_color(w.cget("bg"), t),
                    fg=_map_color(w.cget("fg"), t), selectbackground=t["select_bg"],
                    selectforeground=t["select_fg"], activestyle="none")
    elif cls == "Spinbox":
        w.configure(relief="flat", bd=0, bg=t["entry_bg"], fg=t["fg"], buttonbackground=t["surface_hi"],
                    highlightthickness=1, highlightbackground=t["border_hi"], insertbackground=t["fg"])
    elif cls == "Scale":
        w.configure(bg=_map_color(w.cget("bg"), t), fg=t["fg"], troughcolor=t["bg3"],
                    highlightthickness=0, bd=0, sliderrelief="flat", activebackground=t["accent"])
    elif cls == "Menubutton":
        w.configure(relief="flat", bd=0, bg=_map_color(w.cget("bg"), t), fg=_map_color(w.cget("fg"), t),
                    activebackground=t["border_hi"], text=strip_picto(w.cget("text")))
    elif cls in ("TButton", "TCheckbutton", "TRadiobutton", "TLabel", "TLabelframe", "TMenubutton"):
        try:
            txt = w.cget("text")
            new = strip_picto(txt) if isinstance(txt, str) else txt
            if new != txt:
                w.configure(text=new)
        except Exception:
            swallow('restyle')
    elif cls == "TNotebook":
        try:
            for tab_id in w.tabs():
                txt = w.tab(tab_id, "text")
                new = strip_picto(txt)
                if new != txt:
                    w.tab(tab_id, text=new)
        except Exception:
            swallow('restyle')
    elif cls == "Treeview":
        try:
            for col in w["columns"]:
                txt = w.heading(col, "text")
                new = strip_picto(txt)
                if new != txt:
                    w.heading(col, text=new)
        except Exception:
            swallow('restyle')
