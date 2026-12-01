#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Uruchomienie StudioINOcompare.

    python run.py              # normalnie
    python run.py --version    # wypisuje wersję i kończy
    python run.py --selftest   # buduje okno, sprawdza zasoby i kończy (kod 0 = OK)

Ten sam plik jest punktem wejścia paczki .exe (PyInstaller).
"""

import os
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.version import APP_NAME, VERSION, is_frozen, resource_path  # noqa: E402


def _report_fatal(exc: BaseException) -> None:
    """W wersji okienkowej (.exe bez konsoli) błąd startu musi być widoczny dla użytkownika."""
    import traceback
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    log_path = ""
    try:
        from core.config import Config
        log_path = str(Config.LOG_FILE)
        import logging
        logging.getLogger("ArduinoEditor").critical("Krytyczny błąd aplikacji", exc_info=exc)
    except Exception:
        pass
    sys.stderr.write(text)
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror(APP_NAME, f"Program napotkał krytyczny błąd i zostanie zamknięty.\n\n{exc}\n\n"
                                       f"Szczegóły w pliku logu:\n{log_path}")
        r.destroy()
    except Exception:
        pass


def selftest() -> int:
    """Szybki test paczki: okno, widoki, ikona, zasoby, zapis ustawień."""
    from ui.app_icon import apply_window_icon
    from ui.main_window import ArduinoEditor
    problems = []
    app = ArduinoEditor()
    try:
        app.update()
        if not apply_window_icon(app):
            problems.append("brak ikony okna (assets/icon.*)")
        for key in ("editor", "compare", "build", "ai_chat"):
            try:
                app.show_view(key)
            except Exception as e:
                problems.append(f"widok {key}: {e}")
        if not resource_path("assets", "icon.png").exists():
            problems.append("brak assets/icon.png")
        app.settings.set("_selftest", True)
    finally:
        app.destroy()
    if problems:
        result, code = "SELFTEST FAIL: " + "; ".join(problems), 1
    else:
        result, code = f"SELFTEST OK {APP_NAME} {VERSION}{' (exe)' if is_frozen() else ''}", 0
    print(result)
    # .exe bez konsoli nie ma gdzie wypisać wyniku – zapisujemy też do pliku
    try:
        from pathlib import Path
        from core.config import Config
        out = Path(os.environ.get("STUDIOINO_SELFTEST_OUT") or (Config.APP_DIR / "selftest.txt"))
        out.write_text(result + "\n", encoding="utf-8")
    except Exception:
        pass
    return code


def main(argv) -> int:
    if "--version" in argv:
        print(f"{APP_NAME} {VERSION}")
        return 0
    from ui.app_icon import set_app_user_model_id, apply_window_icon
    set_app_user_model_id()
    if "--selftest" in argv:
        return selftest()
    from ui.main_window import ArduinoEditor
    app = ArduinoEditor()
    apply_window_icon(app)
    app.mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001
        _report_fatal(exc)
        sys.exit(1)
