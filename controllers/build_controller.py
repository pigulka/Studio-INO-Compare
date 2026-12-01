# -*- coding: utf-8 -*-
"""controllers/build_controller.py

Kontroler kompilacji i uploadu (Arduino CLI).

Kroki (bootstrap → compile → upload) są w core/build_pipeline.py i nie wymagają GUI.
Tutaj zostaje tylko to, co dotyczy okna: blokada równoległych operacji, zapis przed
kompilacją, wątek roboczy, wyświetlanie wyniku w panelu Build i logi.

FIX39: upload przeniesiony z ArduinoEditor.upload_current do BuildController.upload().
"""

from __future__ import annotations

import threading
import time
import traceback
import os
from datetime import datetime

from cli.arduino_cli import ArduinoCLIManager
from core import build_pipeline as bp
from core.logger import logger
from core.safe import swallow


class BuildController:
    """Obsługa kompilacji i uploadu przez Arduino CLI.

    Ten kontroler NIE tworzy widgetów. Operuje na interfejsie 'app' (ArduinoEditor):
      - build_panel (set_output, append_output, post_output, start_busy, stop_busy, set_issues)
      - after(ms, fn)
      - _get_default_fqbn(), _get_sketch_target(), _write_build_log(kind, text)
      - _save_before_build(kind), is_build_busy(), _begin_build(kind), _end_build()
      - _last_cli_output_text (atrybut), settings
    """

    def __init__(self, app):
        self.app = app

    # ---------------------------------------------------------------------
    # wspólne
    # ---------------------------------------------------------------------

    def _release(self):
        end = getattr(self.app, "_end_build", None)
        if callable(end):
            try:
                self.app.after(0, end)
            except Exception:
                end()

    def _stop_busy(self, msg: str):
        try:
            self.app.build_panel.stop_busy(msg)
        except Exception:
            swallow('build_controller')

    def _store_log(self, kind: str, text: str):
        """Zapis logu na dysk + zapamiętanie jako ostatni wynik (dla AI). Zwraca ścieżkę lub ''."""
        app, path = self.app, ""
        try:
            path = app._write_build_log(kind, text) or ""
        except Exception:
            swallow('build_controller')
        try:
            app._last_cli_output_text = text
        except Exception:
            swallow('build_controller')
        return path

    def _report_crash(self, what: str, err: Exception, tb_text: str):
        bpnl = self.app.build_panel
        bpnl.append_output("")
        bpnl.append_output("=" * 80)
        bpnl.append_output(f"❌ BŁĄD WYKONANIA {what}")
        bpnl.append_output("=" * 80)
        bpnl.append_output(f"Błąd: {err}")
        bpnl.append_output(tb_text)
        bpnl.append_output("=" * 80)

    def _run_in_thread(self, worker):
        def guarded():
            try:
                worker()
            finally:
                self._release()
        threading.Thread(target=guarded, daemon=True).start()

    # ---------------------------------------------------------------------
    # KOMPILACJA
    # ---------------------------------------------------------------------

    def compile_current(self) -> None:
        """Kompilacja przez Arduino CLI z pełnym logowaniem w czasie rzeczywistym."""
        app = self.app

        # FIX36: niezapisane zmiany trafiają na dysk PRZED kompilacją
        saved_before = []
        saver = getattr(app, "_save_before_build", None)
        if callable(saver):
            if callable(getattr(app, "is_build_busy", None)) and app.is_build_busy():
                app._notify_build_busy()
                return
            ok, saved_before = saver("kompilacja")
            if not ok:
                return

        # FIX34: jedna operacja arduino-cli naraz (kompilacja/upload)
        begin = getattr(app, "_begin_build", None)
        if callable(begin) and not begin("kompilacja"):
            return

        try:
            try:
                app.notebook.select(4)
            except Exception:
                swallow('build_controller')

            fqbn = app._get_default_fqbn()
            target = app._get_sketch_target()
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            diag = [
                "=" * 80,
                "=== ARDUINO CLI COMPILE ===",
                f"Data i czas: {timestamp}",
                f"FQBN       : {fqbn}",
                f"Target     : {target}",
                "Port       : (kompilacja lokalna)",
                f"Wersja CLI : {ArduinoCLIManager.CLI_VERSION}",
                "=" * 80,
                "",
            ]
            app.build_panel.set_output("\n".join(diag))
            app.build_panel.set_issues([])
            app.build_panel.start_busy("🔄 Kompilacja... (zobacz log poniżej)")
            if saved_before:
                app.build_panel.append_output("💾 Zapisano przed kompilacją: " + ", ".join(saved_before))
            app.build_panel.append_output("📦 Rozpoczynanie kompilacji...")
            app.build_panel.append_output(f"📁 Folder projektu: {target}")
            app.build_panel.append_output(f"🔧 Platforma: {fqbn}")
            app.build_panel.append_output("")
        except Exception:
            logger.exception("Przygotowanie kompilacji nieudane")
            self._release()
            return

        def worker():
            try:
                cli = ArduinoCLIManager()
                res = bp.run_compile(cli, fqbn, target, app.build_panel.post_output)
                if not res.ok:
                    app.after(0, lambda: self._ui_compile_failed(res, diag))
                else:
                    app.after(0, lambda: self._ui_compile_ok(res, diag))
            except Exception as e:
                tb = traceback.format_exc()

                def crash(err=e, tb_text=tb):
                    self._report_crash("KOMPILACJI", err, tb_text)
                    self._stop_busy("❌ Błąd kompilacji")
                app.after(0, crash)

        self._run_in_thread(worker)

    def _ui_compile_failed(self, res: bp.CompileOutcome, diag):
        app = self.app
        out = app.build_panel.append_output
        try:
            full_output = bp.compose_log(diag, res.lines, strip=True)
        except Exception:
            full_output = ""
        out("")
        out("=" * 60)
        out("❌ KOMPILACJA NIEUDANA")
        out(f"⏱️ Czas kompilacji: {res.duration:.2f}s")
        if res.infrastructure_failure:
            out(f"🧭 Przyczyna: {res.failure_label}")
            out("📊 Błędy kodu: nie oceniono (kompilacja nie doszła do etapu kodu)")
            out(f"⚠️ Ostrzeżenia kodu: {res.warnings}")
            out("🧱 Błędy infrastruktury: 1")
        else:
            out(f"📊 Błędy kodu: {res.errors}, Ostrzeżenia: {res.warnings}")
        out("=" * 60)
        try:
            app.build_panel.set_issues(res.issues)
        except Exception:
            swallow('build_controller')
        self._store_log("compile_failed", full_output)
        try:
            self._auto_ai_analyze(full_output)
        except Exception:
            logger.debug("Auto AI analyze nieudane", exc_info=True)
        self._stop_busy("❌ Kompilacja NIEUDANA")

    def _ui_compile_ok(self, res: bp.CompileOutcome, diag):
        out = self.app.build_panel.append_output
        out("")
        out("✅ Kompilacja zakończona pomyślnie!")
        out(f"⏱️ Czas kompilacji: {res.duration:.2f}s")
        out(f"📊 Ostrzeżenia: {res.warnings}")
        out("")
        self._stop_busy("✅ Kompilacja UDANA")
        try:
            self._store_log("compile_success", bp.compose_log(diag, res.lines, strip=True))
        except Exception:
            swallow('build_controller')

    def _auto_ai_analyze(self, full_output: str):
        """Automatyczna analiza błędu kompilacji (ustawienie openai_auto_analyze)."""
        app = self.app
        try:
            auto = bool(app.settings.get("openai_auto_analyze", False))
        except Exception:
            auto = False
        if not auto:
            return
        if hasattr(app, "_auto_send_compile_log_to_ai"):
            try:
                app._auto_send_compile_log_to_ai(kind="compile_failed")
                return
            except Exception:
                swallow('build_controller')
        panel = getattr(app, "openai_panel", None) or getattr(app, "local_ai_panel", None)
        if panel:
            panel.analyze_text(full_output)
            try:
                if app.settings.get("openai_auto_open_tab", True):
                    app.notebook.select(getattr(app, "openai_tab", panel))
            except Exception:
                swallow('build_controller')

    # ---------------------------------------------------------------------
    # UPLOAD (compile → upload)
    # ---------------------------------------------------------------------

    def upload(self, port: str, fqbn: str, target: str, saved_before=None) -> None:
        """Kompilacja + wgranie na `port`. Dialog portu, walidacja FQBN i zapis przed
        wgraniem robi wywołujący (ArduinoEditor.upload_current)."""
        app = self.app
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        diag = [
            "=" * 80,
            "=== ARDUINO CLI UPLOAD ===",
            f"Data i czas: {timestamp}",
            f"FQBN       : {fqbn}",
            f"PORT       : {port}",
            f"Target     : {target}",
            f"Wersja CLI : {ArduinoCLIManager.CLI_VERSION}",
            "=" * 80,
            "",
        ]
        bpnl = app.build_panel
        bpnl.set_output("\n".join(diag))
        bpnl.set_issues([])
        if saved_before:
            bpnl.append_output("💾 Zapisano przed wgraniem: " + ", ".join(saved_before))
        bpnl.append_output(f"📤 Rozpoczynanie uploadu na port {port}...")
        bpnl.append_output(f"📁 Folder projektu: {target}")
        bpnl.append_output(f"🔧 Platforma: {fqbn}")
        bpnl.append_output(f"🔌 Port: {port}")
        bpnl.append_output("")

        # FIX34: monitor portu trzyma COM – zwalniamy go przed uploadem
        try:
            sm = getattr(app, "serial_monitor_tab", None)
            if sm is not None and getattr(sm, "is_connected", False):
                sm._disconnect()
                bpnl.append_output("🔌 Zamknięto monitor portu na czas uploadu (port był zajęty).")
        except Exception as e:
            logger.warning(f"Nie udało się zamknąć monitora portu przed uploadem: {e}")

        if not app._begin_build("upload"):
            return
        try:
            bpnl.start_busy("📤 Kompilacja i wgrywanie...")
        except Exception:
            swallow('build_controller')

        def worker():
            t0 = time.time()
            try:
                cli = ArduinoCLIManager()
                comp = bp.run_compile(cli, fqbn, target, bpnl.post_output,
                                      banner="🔨 Kompilacja przed uploadem...")
                if not comp.ok:
                    app.after(0, lambda: self._ui_upload_compile_failed(comp, diag))
                    return
                bpnl.post_output("")
                bpnl.post_output("✅ Kompilacja zakończona pomyślnie!")
                bpnl.post_output(f"📊 Ostrzeżenia: {comp.warnings}")
                bpnl.post_output("")
                up = bp.run_upload(cli, fqbn, port, target, bpnl.post_output)
                total = time.time() - t0
                if not up.ok:
                    app.after(0, lambda: self._ui_upload_failed(comp, up, diag, port))
                    return
                summary = [
                    "", "=" * 80, "📋 PODSUMOWANIE UPLOADU", "=" * 80,
                    "Status      : ✅ UPLOAD UDANY",
                    f"Czas        : {total:.2f} sekund",
                    f"Port        : {port}",
                    f"Platforma   : {fqbn}",
                    f"Kod wyjścia : {up.code}",
                    "=" * 80, "",
                ]
                for line in summary:
                    bpnl.post_output(line)
                full = bp.compose_log(diag, comp.lines, up.lines, summary)
                path = self._store_log("upload_success", full)
                if path:
                    bpnl.post_output(f"📁 Log zapisano: {os.path.basename(path)}")
                app.after(0, lambda: self._stop_busy("✅ Upload UDANY"))
            except Exception as e:
                tb = traceback.format_exc()

                def crash(err=e, tb_text=tb):
                    self._report_crash("UPLOADU", err, tb_text)
                    self._stop_busy("❌ Błąd uploadu")
                app.after(0, crash)

        self._run_in_thread(worker)

    def _ui_upload_compile_failed(self, comp: bp.CompileOutcome, diag):
        app = self.app
        out = app.build_panel.append_output
        full = bp.compose_log(diag, comp.lines)
        out("")
        out("=" * 60)
        out("❌ KOMPILACJA NIEUDANA - przerywam")
        out(f"📊 Błędy: {comp.errors}, Ostrzeżenia: {comp.warnings}")
        out("=" * 60)
        try:
            app.build_panel.set_issues(comp.issues)
        except Exception:
            swallow('build_controller')
        path = self._store_log("compile_failed", full)
        if path:
            out(f"📁 Log zapisano: {os.path.basename(path)}")
        try:
            app._auto_send_compile_log_to_ai(kind="compile_failed")
        except Exception:
            swallow('build_controller')
        self._stop_busy("❌ Kompilacja NIEUDANA")

    def _ui_upload_failed(self, comp: bp.CompileOutcome, up: bp.UploadOutcome, diag, port: str):
        app = self.app
        out = app.build_panel.append_output
        full = bp.compose_log(diag, comp.lines, up.lines)
        out("")
        out("=" * 60)
        out("❌ UPLOAD NIEUDANY")
        out(f"📊 Błędy kompilacji: {comp.errors}, Ostrzeżenia: {comp.warnings}")
        out(f"Błędy uploadu: {up.errors}")
        out("=" * 60)
        try:
            app.build_panel.set_issues(comp.issues)
        except Exception:
            swallow('build_controller')
        path = self._store_log("upload_failed", full)
        if path:
            out(f"📁 Log zapisano: {os.path.basename(path)}")
        if bp.is_esp32_chip_mismatch(up.lines):
            app.after(100, lambda: app._handle_esp32_mismatch(port, "\n".join(up.lines)))
        else:
            try:
                app._auto_send_compile_log_to_ai(kind="upload_failed")
            except Exception:
                swallow('build_controller')
        self._stop_busy("❌ Upload NIEUDANY")
