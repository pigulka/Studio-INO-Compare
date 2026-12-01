"""Motywy i czcionki interfejsu (FIX35: nowoczesny motyw „graphite”)."""

from typing import Optional, Dict
from tkinter import font as tkfont



def _graphite_dark() -> Dict[str, str]:
    return {
        "name": "graphite",
        "mode": "dark",
        # powierzchnie
        "bg": "#0E1116",          # tło aplikacji / edytora
        "bg2": "#12161C",         # panele boczne, paski
        "bg3": "#151A21",         # karty, nagłówek
        "surface_hi": "#1B222B",  # aktywny element, pole
        "border": "#262F3A",
        "border_hi": "#2E3946",
        # tekst
        "fg": "#E6EDF3",
        "fg2": "#9AA7B4",
        "fg3": "#7D8A97",
        "line_fg": "#56616D",
        # akcenty
        "accent": "#4C9AFF",
        "button": "#1F6FEB",
        "button_fg": "#FFFFFF",
        "button_hover": "#388BFD",
        "edit_mode": "#F5A524",
        "edit_mode_fg": "#1A1206",
        "select_bg": "#1B3A5E",
        "select_fg": "#FFFFFF",
        "current_line": "#161C24",
        # stany
        "info_bg": "#12261A", "info_fg": "#3FB950",
        "success": "#3FB950",
        "warn_bg": "#2A2210", "warn_fg": "#F5C451",
        "error_bg": "#2A1517", "error_fg": "#FF8C82",
        "success_bg": "#1F6F43",
        # składnia
        "keyword": "#FF7B72",
        "function": "#D2A8FF",
        "type": "#79C0FF",
        "constant": "#79C0FF",
        "string": "#A5D6FF",
        "comment": "#8B949E",
        "number": "#79C0FF",
        "preproc": "#FFA657",
        # diff
        "diff_add_bg": "#12261A", "diff_del_bg": "#2A1517", "diff_mod_bg": "#2A2210",
        "diff_add_line": "#56D364", "diff_del_line": "#FF8C82", "diff_mod_line": "#F5C451",
        # zgodność z kluczami używanymi w panelach
        "tab_bg": "#12161C", "tab_fg": "#9AA7B4",
        "tab_active_bg": "#0E1116", "tab_active_fg": "#E6EDF3",
        "status_bg": "#1B222B", "status_fg": "#C9D3DD",
        "tree_bg": "#12161C", "tree_fg": "#E6EDF3",
        "tree_sel_bg": "#1B3A5E", "tree_sel_fg": "#FFFFFF",
        "entry_bg": "#0E1116", "entry_fg": "#E6EDF3", "entry_border": "#2E3946",
        "menu_bg": "#151A21", "menu_fg": "#E6EDF3",
        "menu_sel_bg": "#1B3A5E", "menu_sel_fg": "#FFFFFF",
        "editor_bg": "#0E1116",
        "btn_bg": "#1B222B",
        "panel": "#12161C",
        "edit_bg": "#0E1116",
        "read_bg": "#0E1116",
    }


def _graphite_light() -> Dict[str, str]:
    t = _graphite_dark()
    t.update({
        "name": "graphite_light",
        "mode": "light",
        "bg": "#FFFFFF", "bg2": "#F6F8FA", "bg3": "#F0F2F5",
        "surface_hi": "#E8ECF0", "border": "#D8DEE4", "border_hi": "#C9D1D9",
        "fg": "#1F2328", "fg2": "#59636E", "fg3": "#6E7781", "line_fg": "#8C959F",
        "accent": "#0969DA", "button": "#0969DA", "button_hover": "#0860CA",
        "edit_mode": "#BF8700", "edit_mode_fg": "#FFFFFF",
        "select_bg": "#CCE4FF", "select_fg": "#1F2328", "current_line": "#F3F6F9",
        "info_bg": "#DAFBE1", "info_fg": "#1A7F37", "success": "#1A7F37",
        "warn_bg": "#FFF8C5", "warn_fg": "#7D4E00",
        "error_bg": "#FFEBE9", "error_fg": "#CF222E", "success_bg": "#1A7F37",
        "keyword": "#CF222E", "function": "#8250DF", "type": "#0550AE",
        "constant": "#0550AE", "string": "#0A3069", "comment": "#6E7781",
        "number": "#0550AE", "preproc": "#953800",
        "diff_add_bg": "#DAFBE1", "diff_del_bg": "#FFEBE9", "diff_mod_bg": "#FFF8C5",
        "diff_add_line": "#1A7F37", "diff_del_line": "#CF222E", "diff_mod_line": "#7D4E00",
        "tab_bg": "#F6F8FA", "tab_fg": "#59636E", "tab_active_bg": "#FFFFFF", "tab_active_fg": "#1F2328",
        "status_bg": "#F0F2F5", "status_fg": "#59636E",
        "tree_bg": "#F6F8FA", "tree_fg": "#1F2328", "tree_sel_bg": "#CCE4FF", "tree_sel_fg": "#1F2328",
        "entry_bg": "#FFFFFF", "entry_fg": "#1F2328", "entry_border": "#C9D1D9",
        "menu_bg": "#FFFFFF", "menu_fg": "#1F2328", "menu_sel_bg": "#CCE4FF", "menu_sel_fg": "#1F2328",
        "editor_bg": "#FFFFFF", "btn_bg": "#F0F2F5", "panel": "#F6F8FA",
        "edit_bg": "#FFFFFF", "read_bg": "#FFFFFF",
    })
    return t


class _ThemeDict(dict):
    """Słownik motywów; stare nazwy (np. THEMES["deep_black"]) wskazują na nowe."""

    def __missing__(self, key):
        alias = Theme.ALIASES.get(key)
        if alias is not None and alias in self:
            return self[alias]
        raise KeyError(key)


class Theme:
    THEMES = _ThemeDict({
        "graphite": _graphite_dark(),
        "graphite_light": _graphite_light(),
    })
    # Stare nazwy z settings.json (sprzed FIX35) → nowe motywy
    ALIASES = {
        "deep_black": "graphite", "dark": "graphite", "DARK": "graphite",
        "dark_blue": "graphite", "light": "graphite_light", "LIGHT": "graphite_light",
    }

    DEFAULT = "graphite"

    @classmethod
    def resolve(cls, name: Optional[str]) -> str:
        name = cls.ALIASES.get(name or "", name)
        return name if name in cls.THEMES else cls.DEFAULT

    @classmethod
    def get(cls, name: Optional[str] = None) -> dict:
        return cls.THEMES[cls.resolve(name)].copy()

    @classmethod
    def list_names(cls) -> list:
        return list(cls.THEMES.keys())

    @classmethod
    def toggle(cls, current_name: str) -> str:
        return "graphite_light" if cls.resolve(current_name) == "graphite" else "graphite"


class Fonts:
    """Czcionki dobierane z tego, co jest zainstalowane w systemie."""

    UI_CANDIDATES = ("Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text",
                     "Cantarell", "Ubuntu", "DejaVu Sans", "Helvetica")
    MONO_CANDIDATES = ("Cascadia Code", "JetBrains Mono", "Cascadia Mono", "Consolas",
                       "SF Mono", "Menlo", "Ubuntu Mono", "DejaVu Sans Mono", "Courier New")
    _cache: Dict[str, str] = {}

    @classmethod
    def _pick(cls, root, candidates, fallback):
        try:
            available = {f.lower(): f for f in tkfont.families(root)}
        except Exception:
            return fallback
        for c in candidates:
            if c.lower() in available:
                return available[c.lower()]
        return fallback

    @classmethod
    def ui_family(cls, root=None) -> str:
        if "ui" not in cls._cache:
            cls._cache["ui"] = cls._pick(root, cls.UI_CANDIDATES, "TkDefaultFont")
        return cls._cache["ui"]

    @classmethod
    def mono_family(cls, root=None) -> str:
        if "mono" not in cls._cache:
            cls._cache["mono"] = cls._pick(root, cls.MONO_CANDIDATES, "TkFixedFont")
        return cls._cache["mono"]

    @classmethod
    def ui(cls, size: int = 10, weight: str = "normal"):
        return (cls.ui_family(), size, weight) if weight != "normal" else (cls.ui_family(), size)

    @classmethod
    def mono(cls, size: int = 11, weight: str = "normal"):
        return (cls.mono_family(), size, weight) if weight != "normal" else (cls.mono_family(), size)
