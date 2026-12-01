#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Edytor wielozakładkowy (FIX31: bezpieczny odczyt/zapis, FIX32: przełącznik Podgląd/Edycja)"""

from core.safe import swallow
import tkinter as tk
from tkinter import messagebox
import os
import threading
from typing import Dict, Optional
import uuid


from core.file_io import read_text_file, load_code  # noqa: F401 (load_code: zgodność)

# Pliki większe niż ten próg są czytane w tle (z blokadą zapisu do końca ładowania).
ASYNC_LOAD_THRESHOLD = 1024 * 1024

from core.config import Config
from models.dataclasses import FileTab
from core.logger import logger
from tools.autosave import AutoSaveManager
from ui.editors.code_editor import CodeEditor


class MultiFileEditor(tk.Frame):
    def __init__(self, parent, theme: Dict[str, str]):
        super().__init__(parent, bg=theme["bg"])
        self.theme = theme

        self.tabs: Dict[str, FileTab] = {}
        self.current_tab: Optional[str] = None
        self.font_size = 11

        self.on_tab_change_cb = None
        self.on_mode_change_cb = None      # FIX32: cb(editable: bool)
        self.on_save_request_cb = None     # FIX31: cb(tab_id) -> bool (zapis przed zamknięciem)
        self.autosave = None

        self._build()
        self._setup_autosave()

        if not self.tabs:
            self.new_tab()

    # ============================================================
    #  UI
    # ============================================================

    def _build(self) -> None:
        from ui.theme import Fonts
        from ui.widgets.icons import IconButton
        t = self.theme

        # --- pasek zakładek ---
        self.tab_bar = tk.Frame(self, bg=t["bg2"], height=38)
        self.tab_bar.pack(fill="x")
        self.tab_bar.pack_propagate(False)
        self.tab_scroll = tk.Frame(self.tab_bar, bg=t["bg2"])
        self.tab_scroll.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.new_tab_btn = IconButton(self.tab_bar, "plus", lambda: self.new_tab(), theme=t,
                                      size=28, icon_size=15, tooltip="Nowa zakładka (Ctrl+N)")
        self.new_tab_btn.pack(side="right", padx=8, pady=5)
        self.tab_sep = tk.Frame(self, bg=t["border"], height=1)
        self.tab_sep.pack(fill="x")

        # --- nagłówek pliku: ścieżka, format, przełącznik trybu ---
        self.header_bar = tk.Frame(self, bg=t["editor_bg"], height=44)
        self.header_bar.pack(fill="x")
        self.header_bar.pack_propagate(False)

        self.shortcut_lbl = tk.Label(self.header_bar, text="Ctrl+E", bg=t["bg3"], fg=t["fg2"],
                                     font=Fonts.mono(8), padx=6, pady=2,
                                     highlightthickness=1, highlightbackground=t["border_hi"])
        self.shortcut_lbl.pack(side="right", padx=(6, 14))

        # przełącznik segmentowy (ramka = obrys, dwa „przyciski”)
        self.mode_btn = tk.Frame(self.header_bar, bg=t["bg3"], highlightthickness=1,
                                 highlightbackground=t["border_hi"])
        self.mode_btn.pack(side="right", pady=7)
        self._seg_preview = tk.Label(self.mode_btn, text="  Podgląd", font=Fonts.ui(9, "bold"),
                                     padx=10, pady=2, cursor="hand2", takefocus=1, compound="left")
        self._seg_edit = tk.Label(self.mode_btn, text="  Edycja", font=Fonts.ui(9, "bold"),
                                  padx=10, pady=2, cursor="hand2", takefocus=1, compound="left")
        self._seg_preview.pack(side="left", padx=(2, 1), pady=2)
        self._seg_edit.pack(side="left", padx=(1, 2), pady=2)
        self._seg_preview.bind("<Button-1>", lambda e: self.set_edit_mode(False))
        self._seg_edit.bind("<Button-1>", lambda e: self._request_edit())
        for w in (self._seg_preview, self._seg_edit):
            w.bind("<Return>", lambda e, w=w: w.event_generate("<Button-1>"))
        self._mode_icons = {}

        self.format_lbl = tk.Label(self.header_bar, text="", bg=t["editor_bg"], fg=t["fg"],
                                   font=Fonts.mono(8), padx=6, pady=1,
                                   highlightthickness=1, highlightbackground=t["border_hi"])
        self.current_file_label = tk.Label(self.header_bar, text="(brak pliku)", bg=t["editor_bg"],
                                           fg=t["fg2"], font=Fonts.ui(9), anchor="w", padx=14,
                                           cursor="hand2")
        self.current_file_label.pack(side="left")
        self.format_lbl.pack(side="left", padx=(0, 8))
        self.current_file_label.bind("<Button-1>", self._on_header_click)
        self.header_sep = tk.Frame(self, bg=t["border"], height=1)
        self.header_sep.pack(fill="x")

        # --- baner trybu podglądu ---
        self.banner = tk.Frame(self, bg=t["bg3"])
        self.banner_lbl = tk.Label(self.banner, text="Tryb podglądu – plik jest chroniony przed "
                                   "przypadkową zmianą. Naciśnij Ctrl+E albo kliknij „Edycja”.",
                                   bg=t["bg3"], fg=t["fg2"], font=Fonts.ui(9), anchor="w", padx=14, pady=5)
        self.banner_lbl.pack(side="left", fill="x", expand=True)
        self.banner_btn = tk.Label(self.banner, text="Edytuj", bg=t["bg3"], fg=t["fg"],
                                   font=Fonts.ui(9, "bold"), padx=10, pady=2, cursor="hand2",
                                   highlightthickness=1, highlightbackground=t["border_hi"])
        self.banner_btn.pack(side="right", padx=14, pady=4)
        self.banner_btn.bind("<Button-1>", lambda e: self._request_edit())

        # --- edytor z krawędzią trybu ---
        self.edit_body = tk.Frame(self, bg=t["editor_bg"])
        self.edit_body.pack(fill="both", expand=True)
        self.mode_edge = tk.Frame(self.edit_body, bg=t["editor_bg"], width=3)
        self.mode_edge.pack(side="left", fill="y")
        self.editor = CodeEditor(self.edit_body, self.theme)
        self.editor.pack(side="left", fill="both", expand=True)
        self.editor.on_modified_cb = self._on_editor_modified

        # Pisanie w trybie podglądu → podpowiedź zamiast „martwej” klawiatury
        self.editor.text.bind("<Key>", self._on_key_in_preview, add="+")
        self.editor.text.bind("<Control-e>", lambda e: (self.toggle_edit_mode(), "break")[1])
        self.editor.text.bind("<Control-E>", lambda e: (self.toggle_edit_mode(), "break")[1])

    def _setup_autosave(self) -> None:
        try:
            top = self.winfo_toplevel()
            settings = getattr(top, "settings", None)

            if settings is None or not hasattr(settings, "get"):
                self.autosave = None
                return

            enabled = bool(settings.get("autosave_enabled", False))
            interval_ms = int(settings.get("autosave_interval", Config.AUTOSAVE_INTERVAL_MS))
            interval_ms = max(1000, interval_ms)

            if not enabled:
                self.autosave = None
                return

            self.autosave = AutoSaveManager(self)
            self.autosave.enabled = True
            self.autosave.interval = interval_ms
            self.autosave.start()

            logger.info(f"AutoSave włączony (interval={interval_ms}ms)")

        except Exception as e:
            logger.error(f"Błąd inicjalizacji autosave: {e}")
            self.autosave = None

    # ============================================================
    #  Tabs & Asynchronous File Loading
    # ============================================================

    def new_tab(self, path: Optional[str] = None, content: str = "", **file_attrs) -> str:
        tab_id = str(uuid.uuid4())[:8]

        tab = FileTab(
            tab_id=tab_id,
            path=path,
            content=content or "",
            modified=False,
            cursor_pos="1.0",
            **file_attrs,
        )
        self.tabs[tab_id] = tab

        self._create_tab_button(tab_id)
        self.switch_to(tab_id)

        logger.info(f"Utworzono zakładkę {tab_id}")
        return tab_id

    # ------------------------------------------------------------
    #  FIX32: tryb Podgląd / Edycja
    # ------------------------------------------------------------

    def _open_in_preview_default(self) -> bool:
        """Czy pliki z dysku otwierać w trybie podglądu (ustawienie użytkownika)."""
        try:
            settings = getattr(self.winfo_toplevel(), "settings", None)
            if settings is not None:
                return bool(settings.get("open_files_in_preview", True))
        except Exception:
            swallow('multi_file_editor')
        return True

    def get_active_tab(self) -> Optional[FileTab]:
        if self.current_tab and self.current_tab in self.tabs:
            return self.tabs[self.current_tab]
        return None

    def is_active_editable(self) -> bool:
        tab = self.get_active_tab()
        return bool(tab and tab.editable and not tab.loading and not tab.load_error)

    def set_edit_mode(self, editable: bool, tab_id: Optional[str] = None) -> None:
        tab_id = tab_id or self.current_tab
        if not tab_id or tab_id not in self.tabs:
            return
        tab = self.tabs[tab_id]
        if tab.loading or tab.load_error:
            editable = False
        tab.editable = bool(editable)
        if tab_id == self.current_tab:
            self._apply_text_state()
            self._update_mode_button()
            self._update_header()
            try:
                self.editor.text.focus_set()
            except Exception:
                swallow('multi_file_editor')
        self._notify_mode_change()

    def toggle_edit_mode(self) -> None:
        tab = self.get_active_tab()
        if tab is None:
            return
        if tab.loading:
            self._flash_mode_button("⏳ Wczytywanie…")
            return
        if tab.load_error:
            self._flash_mode_button("⚠ Błąd odczytu")
            return
        self.set_edit_mode(not tab.editable)

    def _apply_text_state(self) -> None:
        try:
            self.editor.text.configure(state="normal" if self.is_active_editable() else "disabled")
        except Exception:
            swallow('multi_file_editor')

    def _mode_colors(self, editable: bool) -> tuple:
        if editable:
            return self.theme.get("edit_mode", "#F5A524"), self.theme.get("edit_mode_fg", "#1A1206")
        return self.theme.get("surface_hi", "#2A3441"), self.theme.get("fg", "#E6EDF3")

    def _update_mode_button(self) -> None:
        try:
            t = self.theme
            tab = self.get_active_tab()
            editable = self.is_active_editable()
            if tab is None:
                return
            off_bg, off_fg = t["bg3"], t["fg2"]
            on_bg, on_fg = self._mode_colors(editable)
            if tab.loading or tab.load_error:
                self._seg_preview.config(text="  " + ("Wczytywanie…" if tab.loading else "Błąd odczytu"),
                                         bg=t["error_bg"] if tab.load_error else on_bg,
                                         fg=t["error_fg"] if tab.load_error else on_fg,
                                         image=self._seg_icon("lock", t["fg2"]))
                self._seg_edit.config(bg=off_bg, fg=t.get("fg3", off_fg),
                                      image=self._seg_icon("pencil", t.get("fg3", off_fg)))
            elif editable:
                self._seg_preview.config(text="  Podgląd", bg=off_bg, fg=off_fg,
                                         image=self._seg_icon("lock", off_fg))
                self._seg_edit.config(bg=on_bg, fg=on_fg, image=self._seg_icon("pencil", on_fg))
            else:
                self._seg_preview.config(text="  Podgląd", bg=on_bg, fg=on_fg,
                                         image=self._seg_icon("lock", on_fg))
                self._seg_edit.config(bg=off_bg, fg=off_fg, image=self._seg_icon("pencil", off_fg))
            self.mode_btn.config(bg=off_bg, highlightbackground=t["border_hi"])
            # krawędź edytora i baner
            self.mode_edge.config(bg=t["edit_mode"] if editable else t["editor_bg"])
            show_banner = bool(tab.path) and not editable and not tab.loading and not tab.load_error
            if show_banner and not self.banner.winfo_ismapped():
                self.banner.pack(fill="x", before=self.edit_body)
            elif not show_banner and self.banner.winfo_ismapped():
                self.banner.pack_forget()
            self._style_tabs()
        except Exception as e:
            logger.debug(f"_update_mode_button: {e}")

    def _flash_mode_button(self, text: str) -> None:
        try:
            self.banner_lbl.config(text=text, fg=self.theme["fg"])
            if not self.banner.winfo_ismapped():
                self.banner.pack(fill="x", before=self.edit_body)
            self.after(1600, self._restore_banner)
        except Exception:
            swallow('multi_file_editor')

    def _on_key_in_preview(self, e) -> Optional[str]:
        """W trybie podglądu klawisz znakowy pokazuje podpowiedź (nawigacja działa dalej)."""
        try:
            if self.is_active_editable():
                return None
            ctrl = bool(e.state & 0x4)
            if not ctrl and (e.char and e.char.isprintable() or e.keysym in ("BackSpace", "Delete", "Return", "Tab")):
                self._flash_mode_button("🔒 Podgląd – Ctrl+E aby edytować")
        except Exception:
            swallow('multi_file_editor')
        return None

    def _notify_mode_change(self) -> None:
        cb = getattr(self, "on_mode_change_cb", None)
        if callable(cb):
            try:
                cb(self.is_active_editable())
            except Exception as ex:
                logger.debug(f"on_mode_change_cb error: {ex}")

    # ------------------------------------------------------------
    #  Otwieranie plików (FIX31)
    # ------------------------------------------------------------

    def open_file_in_tab(self, path: str, editable: Optional[bool] = None) -> Optional[str]:
        """
        Otwiera plik w zakładce.

        FIX31: zwykłe szkice (< 1 MB) czytamy synchronicznie – trwa to
        milisekundy, a dzięki temu zakładka nigdy nie zawiera tekstu
        zastępczego, który dałoby się przypadkiem zapisać na dysk.
        Większe pliki czytamy w tle, z zablokowanym zapisem do końca odczytu.
        """
        try:
            path = str(path)
        except Exception:
            return None

        if not path or not os.path.exists(path):
            return None

        # Jeśli plik jest już otwarty, przełącz na niego
        for tid, tab in self.tabs.items():
            try:
                if tab.path and os.path.normpath(tab.path) == os.path.normpath(path):
                    self.switch_to(tid)
                    return tid
            except Exception:
                swallow('multi_file_editor')

        if editable is None:
            editable = not self._open_in_preview_default()

        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0

        if size <= ASYNC_LOAD_THRESHOLD:
            try:
                tf = read_text_file(path)
            except Exception as e:
                logger.error(f"Błąd odczytu pliku {path}: {e}")
                return self.new_tab(
                    path=path,
                    content=f"// Nie udało się wczytać pliku:\n// {e}\n",
                    load_error=str(e),
                    editable=False,
                )
            pristine = self._pristine_untitled_tabs()
            tid = self.new_tab(
                path=path, content=tf.text,
                encoding=tf.encoding, newline=tf.newline, bom=tf.bom,
                editable=editable,
            )
            # FIX35: pusta, nietknięta zakładka „Nowy” znika po otwarciu pliku
            for old_id in pristine:
                self.close_tab(old_id)
            return tid

        # Duży plik – odczyt w tle
        tab_id = self.new_tab(path=path, content="// Wczytywanie dużego pliku…",
                              loading=True, editable=False)

        def _async_load():
            try:
                result = read_text_file(path)
                err = None
            except Exception as e:  # noqa: BLE001
                result, err = None, str(e)
            try:
                self.after(0, lambda: self._on_file_loaded(tab_id, result, err, editable))
            except Exception:
                swallow('multi_file_editor')

        threading.Thread(target=_async_load, daemon=True).start()
        return tab_id

    def _pristine_untitled_tabs(self) -> list:
        out = []
        for tid, tab in self.tabs.items():
            content = tab.content
            if tid == self.current_tab:
                try:
                    content = self.editor.get_content()
                except Exception:
                    swallow('multi_file_editor')
            if not tab.path and not tab.modified and not (content or "").strip():
                out.append(tid)
        return out

    def _on_file_loaded(self, tab_id: str, result, error: Optional[str] = None,
                        editable: bool = False) -> None:
        """Kiedy duży plik zostanie odczytany z dysku, aktualizujemy bufor i widok."""
        if tab_id not in self.tabs:
            return
        tab = self.tabs[tab_id]
        tab.loading = False
        if error or result is None:
            tab.load_error = error or "nieznany błąd"
            tab.content = f"// Nie udało się wczytać pliku:\n// {tab.load_error}\n"
            tab.editable = False
        else:
            tab.content = result.text
            tab.encoding, tab.newline, tab.bom = result.encoding, result.newline, result.bom
            tab.editable = editable
        if self.current_tab == tab_id:
            self._apply_content_to_editor(tab.content)
            self._update_mode_button()
            self._update_header()
            self._notify_mode_change()

    def _apply_content_to_editor(self, content: str, read_only: Optional[bool] = None) -> None:
        """Wstawia tekst do edytora i ustawia stan zgodny z trybem zakładki."""
        try:
            self.editor.text.configure(state="normal")
            self.editor.set_content(content)
            if read_only is None:
                self._apply_text_state()
            elif read_only:
                self.editor.text.configure(state="disabled")
        except Exception as e:
            logger.debug(f"Błąd przy stosowaniu treści edytora: {e}")

    def _create_tab_button(self, tab_id: str) -> None:
        from ui.theme import Fonts
        t = self.theme
        tab = self.tabs[tab_id]
        name = os.path.basename(tab.path) if tab.path else "Nowy"

        frame = tk.Frame(self.tab_scroll, bg=t["bg2"], cursor="hand2")
        frame.pack(side="left", padx=(0, 2), pady=(6, 0), fill="y")
        topline = tk.Frame(frame, bg=t["bg2"], height=2)
        topline.pack(fill="x", side="top")
        inner = tk.Frame(frame, bg=t["bg2"])
        inner.pack(fill="both", expand=True)

        icon = tk.Label(inner, bg=t["bg2"])
        icon.pack(side="left", padx=(10, 4))
        btn = tk.Label(inner, text=name, bg=t["bg2"], fg=t["fg2"], font=Fonts.ui(9), cursor="hand2")
        btn.pack(side="left")
        mod_label = tk.Label(inner, text="", bg=t["bg2"], fg=t["edit_mode"], font=Fonts.ui(9))
        mod_label.pack(side="left", padx=(4, 0))
        close = tk.Label(inner, text="×", bg=t["bg2"], fg=t["fg3"], font=Fonts.ui(11),
                         cursor="hand2", padx=6)
        close.pack(side="left", padx=(2, 4))

        for w in (frame, inner, icon, btn):
            w.bind("<Button-1>", lambda e, tid=tab_id: self.switch_to(tid))
        for w in (frame, inner, icon, btn, mod_label):
            w.bind("<Button-2>", lambda e, tid=tab_id: self.close_tab(tid))
        close.bind("<Button-1>", lambda e, tid=tab_id: self.close_tab(tid))
        close.bind("<Enter>", lambda e: close.config(fg=self.theme["fg"]))
        close.bind("<Leave>", lambda e: close.config(fg=self.theme["fg3"]))

        tab.button_frame = frame
        tab.button = btn
        tab.mod_label = mod_label
        tab._ui = {"top": topline, "inner": inner, "icon": icon, "close": close}

    def _update_header(self) -> None:
        try:
            if not self.current_tab or self.current_tab not in self.tabs:
                self.current_file_label.config(text="(brak pliku)")
                self.format_lbl.pack_forget()
                return

            tab = self.tabs[self.current_tab]
            if tab.path:
                fmt = tab.encoding.upper().replace("CP", "CP-")
                if tab.bom:
                    fmt += " BOM"
                fmt += " · " + ("CRLF" if tab.newline == "\r\n" else "LF")
                self.current_file_label.config(text=str(tab.path))
                self.format_lbl.config(text=fmt)
                if not self.format_lbl.winfo_ismapped():
                    self.format_lbl.pack(side="left", padx=(0, 8))
            else:
                self.current_file_label.config(text="Nowy plik (niezapisany)")
                self.format_lbl.pack_forget()
        except Exception:
            swallow('multi_file_editor')
        self._update_mode_button()

    def _on_header_click(self, _event=None) -> None:
        try:
            if not self.tabs:
                return

            menu = tk.Menu(self, tearoff=0)
            for tid, tab in self.tabs.items():
                name = os.path.basename(tab.path) if tab.path else "Nowy"
                prefix = "✓ " if tid == self.current_tab else "  "
                menu.add_command(label=prefix + name, command=lambda t=tid: self.switch_to(t))

            menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        except Exception as e:
            logger.debug(f"_on_header_click error: {e}")

    def switch_to(self, tab_id: str) -> None:
        if tab_id not in self.tabs:
            return

        if self.current_tab and self.current_tab in self.tabs:
            try:
                prev = self.tabs[self.current_tab]
                prev.content = self.editor.get_content()
                prev.cursor_pos = self.editor.text.index("insert")
            except Exception:
                swallow('multi_file_editor')
               
            try:
                prev.modified = bool(getattr(self.editor, "modified", False))
            except Exception:
                swallow('multi_file_editor')

        self.current_tab = tab_id
        tab = self.tabs[tab_id]

        try:
            self._apply_content_to_editor(tab.content or "")
            # set_content() zeruje flagę edytora – przywracamy stan zakładki
            self.editor.modified = bool(tab.modified)
        except Exception:
            swallow('multi_file_editor')

        try:
            self.editor.text.mark_set("insert", tab.cursor_pos or "1.0")
            self.editor.text.see(tab.cursor_pos or "1.0")
            self.editor.text.focus_set()
        except Exception:
            swallow('multi_file_editor')

        self._style_tabs()

        if callable(self.on_tab_change_cb):
            try:
                self.on_tab_change_cb(tab_id, tab.path if tab else None)
            except Exception as e:
                logger.debug(f"on_tab_change_cb error: {e}")

            try:
                self.editor.text.focus_set()
            except Exception:
                swallow('multi_file_editor')

            try:
                self.editor.text.event_generate("<KeyRelease>")
            except Exception:
                swallow('multi_file_editor')

        self._update_header()
        self._notify_mode_change()
        logger.debug(f"Przełączono na zakładkę {tab_id}")

    def select_tab(self, tab_id: str) -> None:
        self.switch_to(tab_id)

    def close_tab(self, tab_id: str) -> bool:
        if tab_id not in self.tabs:
            return True

        tab = self.tabs[tab_id]

        if getattr(tab, "modified", False):
            result = messagebox.askyesnocancel(
                "Zamknij zakładkę",
                f"Plik {'bez nazwy' if not tab.path else os.path.basename(tab.path)} został zmodyfikowany.\n"
                "Zapisać zmiany?",
            )
            if result is None:
                return False
            if result:
                # FIX31: „Tak” wcześniej zamykało zakładkę BEZ zapisu.
                saved = False
                cb = self.on_save_request_cb
                if callable(cb):
                    try:
                        self.switch_to(tab_id)
                        saved = bool(cb(tab_id))
                    except Exception as e:
                        logger.error(f"Zapis przed zamknięciem nie powiódł się: {e}")
                if not saved:
                    return False

        try:
            if tab.button_frame:
                tab.button_frame.destroy()
        except Exception:
            swallow('multi_file_editor')

        try:
            del self.tabs[tab_id]
        except Exception:
            swallow('multi_file_editor')

        if self.current_tab == tab_id:
            if self.tabs:
                self.switch_to(list(self.tabs.keys())[0])
            else:
                self.current_tab = None
                self.new_tab()

        logger.info(f"Zamknięto zakładkę {tab_id}")
        return True

    def mark_modified(self, tab_id: str, modified: bool) -> None:
        if tab_id not in self.tabs:
            return

        tab = self.tabs[tab_id]
        tab.modified = bool(modified)

        try:
            if tab.mod_label:
                tab.mod_label.config(text="●" if tab.modified else "")
        except Exception:
            swallow('multi_file_editor')

    # ============================================================
    #  Compatibility layer
    # ============================================================

    def set_font_size(self, size: int) -> None:
        try:
            self.font_size = int(size)
        except Exception:
            return

        try:
            if hasattr(self.editor, "set_font_size"):
                self.editor.set_font_size(self.font_size)
        except Exception:
            swallow('multi_file_editor')

    def update_theme(self, theme: Dict[str, str]) -> None:
        self.theme = theme
        t = theme
        self._mode_icons = {}
        try:
            self.configure(bg=t["bg"])
            self.tab_bar.configure(bg=t["bg2"])
            self.tab_scroll.configure(bg=t["bg2"])
            self.tab_sep.configure(bg=t["border"])
            self.header_sep.configure(bg=t["border"])
            self.header_bar.configure(bg=t["editor_bg"])
            self.current_file_label.configure(bg=t["editor_bg"], fg=t["fg2"])
            self.format_lbl.configure(bg=t["editor_bg"], fg=t["fg"], highlightbackground=t["border_hi"])
            self.shortcut_lbl.configure(bg=t["bg3"], fg=t["fg2"], highlightbackground=t["border_hi"])
            self.banner.configure(bg=t["bg3"])
            self.banner_lbl.configure(bg=t["bg3"], fg=t["fg2"])
            self.banner_btn.configure(bg=t["bg3"], fg=t["fg"], highlightbackground=t["border_hi"])
            self.edit_body.configure(bg=t["editor_bg"])
            self.new_tab_btn.update_theme(t)
        except Exception:
            swallow('multi_file_editor')

        try:
            if hasattr(self.editor, "update_theme"):
                self.editor.update_theme(t)
        except Exception:
            swallow('multi_file_editor')

        self._update_header()

    def get_active_content(self) -> str:
        try:
            return self.editor.get_content()
        except Exception:
            return ""

    def get_active_path(self) -> Optional[str]:
        try:
            if self.current_tab and self.current_tab in self.tabs:
                return self.tabs[self.current_tab].path
        except Exception:
            swallow('multi_file_editor')
        return None

    def set_active_modified(self, modified: bool) -> None:
        if not self.current_tab or self.current_tab not in self.tabs:
            return
        self.tabs[self.current_tab].modified = bool(modified)
        try:
            self.editor.modified = bool(modified)
        except Exception:
            swallow('multi_file_editor')
        self.mark_modified(self.current_tab, bool(modified))

    def set_active_path(self, path: str) -> None:
        if not self.current_tab or self.current_tab not in self.tabs:
            return
        self.tabs[self.current_tab].path = path
        self._update_header()

    def get_all_modified_content(self) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []

        try:
            if self.current_tab and self.current_tab in self.tabs:
                self.tabs[self.current_tab].content = self.editor.get_content()
        except Exception:
            swallow('multi_file_editor')

        for tid, tab in self.tabs.items():
            try:
                if not getattr(tab, "modified", False):
                    continue

                path = str(getattr(tab, "path", "") or "")
                content = str(getattr(tab, "content", "") or "")

                if tid == self.current_tab:
                    try:
                        content = self.editor.get_content()
                    except Exception:
                        swallow('multi_file_editor')

                if not content.strip():
                    continue

                out.append((path, content))
            except Exception:
                swallow('multi_file_editor')

        return out

    def clear_modified_flags(self) -> None:
        for tid, tab in self.tabs.items():
            try:
                tab.modified = False
                self.mark_modified(tid, False)
            except Exception:
                swallow('multi_file_editor')

    @property
    def modified(self) -> bool:
        try:
            return bool(self.editor.modified)
        except Exception:
            return False

    def get_content(self) -> str:
        return self.get_active_content()

    def set_content(self, text: str) -> None:
        try:
            self.editor.set_content(text)
        except Exception:
            swallow('multi_file_editor')

    def goto_line(self, ln: int, col: int = 0) -> None:
        try:
            self.editor.goto_line(int(ln))
        except Exception:
            swallow('multi_file_editor')
           
    def _on_editor_modified(self) -> None:
        try:
            if not self.current_tab or self.current_tab not in self.tabs:
                return
            self.mark_modified(self.current_tab, True)
        except Exception as e:
            logger.debug(f"_on_editor_modified error: {e}")
            
    def get_active_text_widget(self) -> Optional[tk.Text]:
        try:
            return self.editor.text
        except Exception:
            return None

    def _request_edit(self) -> None:
        tab = self.get_active_tab()
        if tab is not None and (tab.loading or tab.load_error):
            self._flash_mode_button("Wczytywanie…" if tab.loading else "Błąd odczytu – edycja niedostępna")
            return
        self.set_edit_mode(True)

    def _seg_icon(self, name: str, color: str):
        """Mała ikona w PhotoImage (Label nie przyjmuje Canvas) – cache po kolorze."""
        key = (name, color)
        img = self._mode_icons.get(key)
        if img is None:
            from ui.widgets.icons import draw_icon
            size = 14
            img = tk.PhotoImage(width=size, height=size)
            cv = tk.Canvas(self, width=size, height=size)
            draw_icon(cv, name, size, color)
            # rasteryzacja: punktowo na podstawie elementów Canvas (find_overlapping)
            for y in range(size):
                row = []
                for x in range(size):
                    hit = cv.find_overlapping(x + 0.3, y + 0.3, x + 0.7, y + 0.7)
                    row.append(color if hit else "")
                for x, c in enumerate(row):
                    if c:
                        img.put(c, (x, y))
            cv.destroy()
            self._mode_icons[key] = img
        return img

    def _restore_banner(self) -> None:
        try:
            self.banner_lbl.config(
                text="Tryb podglądu – plik jest chroniony przed przypadkową zmianą. "
                     "Naciśnij Ctrl+E albo kliknij „Edycja”.",
                fg=self.theme["fg2"])
            self._update_mode_button()
        except Exception:
            swallow('multi_file_editor')

    def _style_tabs(self) -> None:
        t = self.theme
        for tid, tab in self.tabs.items():
            ui = getattr(tab, "_ui", None)
            if not ui:
                continue
            active = tid == self.current_tab
            bg = t["editor_bg"] if active else t["bg2"]
            fg = t["fg"] if active else t["fg2"]
            editing = bool(tab.editable and not tab.loading and not tab.load_error)
            line = (t["edit_mode"] if editing else t["accent"]) if active else bg
            try:
                tab.button_frame.config(bg=bg)
                ui["top"].config(bg=line)
                ui["inner"].config(bg=bg)
                tab.button.config(bg=bg, fg=fg)
                tab.mod_label.config(bg=bg, fg=t["edit_mode"])
                ui["close"].config(bg=bg)
                if tab.path:
                    icol = t["edit_mode"] if editing else (t["fg2"] if active else t.get("fg3", t["fg2"]))
                    ui["icon"].config(bg=bg, image=self._seg_icon("pencil" if editing else "lock", icol))
                else:
                    ui["icon"].config(bg=bg, image=self._seg_icon("file", t["fg2"]))
            except Exception:
                swallow('multi_file_editor')
