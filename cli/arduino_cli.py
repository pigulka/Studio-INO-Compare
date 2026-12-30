# NOTE: patched for split
from core.safe import swallow
from models.dataclasses import CompileIssue

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – cli.arduino_cli."""

import re
import os
import sys
import subprocess
import threading
import json
from typing import List, Tuple, Optional, Callable
import urllib.request
import zipfile
import tarfile
import hashlib
import shutil

from core.logger import logger

from core.config import Config
from core.utils import _get_proxy_env  # FIX33: proxy było po cichu ignorowane


def classify_cli_failure(output: str) -> str:
    """Klasyfikuje przyczynę błędu Arduino CLI na podstawie tekstu wyjściowego."""
    text = (output or "").lower()

    network_tokens = (
        "connecttimeout", "connect timeout", "timed out", "timeout",
        "context deadline exceeded", "connectex", "connection refused",
        "connection reset", "could not resolve host", "no such host",
        "temporary failure in name resolution", "network is unreachable",
    )
    if any(token in text for token in network_tokens):
        return "network_timeout"

    if ("package_index" in text or "library_index" in text or "index file" in text) and (
        "nie można odnaleźć" in text or "cannot find" in text or "not found" in text or "no such file" in text
    ):
        return "missing_index"

    if "serial-discovery not found" in text or "mdns-discovery not found" in text:
        return "missing_discovery_tool"

    if ("platform" in text and "not found" in text) or "platform not installed" in text or "not found in any known index" in text:
        return "missing_core"

    if re.search(r"^.*?:\d+:\d+:\s*(fatal error|error):", output or "", re.MULTILINE | re.IGNORECASE):
        return "compile_error"

    return "cli_error"


def cli_failure_label(kind: str) -> str:
    labels = {
        "network_timeout": "problem sieciowy / timeout HTTPS",
        "missing_index": "brak lokalnych indeksów Arduino",
        "missing_core": "brak zainstalowanej platformy/core",
        "missing_discovery_tool": "brak narzędzia discovery Arduino CLI",
        "compile_error": "błąd kompilacji szkicu",
        "execution_error": "błąd uruchomienia Arduino CLI",
        "cli_error": "błąd Arduino CLI",
    }
    return labels.get(kind, kind or "nieznany błąd")


def format_cli_failure_summary(output: str, returncode: int | None = None) -> str:
    kind = classify_cli_failure(output)
    rc = "?" if returncode is None else str(returncode)
    return f"[DIAG] Typ: {cli_failure_label(kind)} | kod wyjścia: {rc}"


def format_cli_diagnostic(*, command: str, returncode: int, stdout: str = "", stderr: str = "") -> str:
    return (
        "ARDUINO CLI DIAGNOSTIC\n"
        f"COMMAND: {command}\n"
        f"RETURN CODE: {returncode}\n"
        f"TYPE: {cli_failure_label(classify_cli_failure((stdout or '') + '\n' + (stderr or '')))}\n"
        "STDOUT:\n" + (stdout or "(puste)") + "\n"
        "STDERR:\n" + (stderr or "(puste)")
    )


class ArduinoCLIManager:
    CLI_VERSION = "1.6.1"

    # FIX44: sumy SHA-256 wpisane w kod (pobrane z wydania v1.6.1 i sprawdzone na prawdziwych
    # plikach). Dzięki temu podmiana pliku checksums na serwerze nic nie zmienia.
    # Dla wersji bez wpisu program wraca do sum pobieranych z wydania.
    PINNED_SHA256 = {
        "arduino-cli_1.6.1_Linux_64bit.tar.gz": "dfc19ec8da960ac5ab8b527a8964ce1ba9252b29bf025971c496efc3294f24c4",
        "arduino-cli_1.6.1_Linux_ARM64.tar.gz": "99d1399218d0ff6979356c922a90758829537ca69835dc0cd85244cf6bb985c6",
        "arduino-cli_1.6.1_Windows_64bit.zip": "af2575009a30a0e7963985322857c8ec2439f8ed026c06f293219ee314f99d87",
        "arduino-cli_1.6.1_macOS_64bit.tar.gz": "b8573ef13a7bac853028d70dcb286df98ca925f5f747c03f3f3adebf012c8271",
        "arduino-cli_1.6.1_macOS_ARM64.tar.gz": "cd697d98d9ae4453e20d3858cb10526180a6cf1d56bf410894ffaee74a8e1c72",
    }

    def _archive_name(self) -> str:
        """Nazwa archiwum dla tej platformy (macOS to .tar.gz, nie .zip; ARM64 osobno)."""
        import platform
        v = self.CLI_VERSION
        arm = platform.machine().lower() in ("arm64", "aarch64")
        if sys.platform.startswith("win"):
            return f"arduino-cli_{v}_Windows_64bit.zip"
        if sys.platform == "darwin":
            return f"arduino-cli_{v}_macOS_{'ARM64' if arm else '64bit'}.tar.gz"
        return f"arduino-cli_{v}_Linux_{'ARM64' if arm else '64bit'}.tar.gz"
   
    def __init__(self):
        self.app_dir = Config.APP_DIR
        self.tools_dir = self.app_dir / "tools"
        self.cli_path = self.tools_dir / "arduino-cli.exe"
        if not sys.platform.startswith("win"):
            self.cli_path = self.tools_dir / "arduino-cli"
        self.tools_dir.mkdir(parents=True, exist_ok=True)
        self.last_command = ""
        self.last_args = []
        self.last_returncode = None
        self.last_output = ""
        self.last_stdout = ""
        self.last_stderr = ""
        self.last_failure_kind = None

    def find_cli(self) -> Optional[str]:
        if self.cli_path.exists():
            return str(self.cli_path)

        path_in_env = shutil.which("arduino-cli")
        if path_in_env:
            return path_in_env

        return None

    @staticmethod
    def _sha256_of(path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
        return h.hexdigest()

    DOWNLOAD_TIMEOUT_S = 30        # limit na brak danych z serwera (każde czytanie bloku)
    DOWNLOAD_TOTAL_LIMIT_S = 600   # twardy limit całego pobierania
    DOWNLOAD_MAX_BYTES = 200 * 1024 * 1024

    def _download(self, url: str, dest) -> None:
        """Pobiera plik strumieniowo z limitem czasu, limitem rozmiaru i logiem postępu."""
        import time
        t0 = time.monotonic()
        done = 0
        last_log = 0
        with urllib.request.urlopen(url, timeout=self.DOWNLOAD_TIMEOUT_S) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                done += len(chunk)
                if done > self.DOWNLOAD_MAX_BYTES:
                    raise RuntimeError("Pobierany plik jest większy niż dozwolony limit.")
                if time.monotonic() - t0 > self.DOWNLOAD_TOTAL_LIMIT_S:
                    raise RuntimeError("Przekroczono łączny czas pobierania Arduino CLI.")
                f.write(chunk)
                if done - last_log >= 2 * 1024 * 1024:
                    last_log = done
                    pct = f" ({done * 100 // total}%)" if total else ""
                    logger.info(f"Pobrano {done // (1024 * 1024)} MB{pct}")
        if total and done != total:
            raise RuntimeError(f"Pobrano {done} B zamiast {total} B – połączenie przerwane.")

    def _expected_sha256(self, archive_name: str) -> str:
        """Zwraca skrót SHA-256 archiwum: wpisany w kod, a dla nieznanej wersji z checksums wydania."""
        pinned = self.PINNED_SHA256.get(archive_name)
        if pinned:
            return pinned.lower()
        url = (f"https://github.com/arduino/arduino-cli/releases/download/"
               f"v{self.CLI_VERSION}/{self.CLI_VERSION}-checksums.txt")
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                text = r.read().decode("utf-8", "replace")
        except Exception as e:
            raise RuntimeError(f"Nie udało się pobrać sum kontrolnych Arduino CLI.\n{url}\n{e}") from e
        for line in text.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[-1].lstrip("*") == archive_name:
                return parts[0].lower()
        raise RuntimeError(f"Brak sumy kontrolnej dla pliku {archive_name} w pliku checksums.")

    @staticmethod
    def _check_member_names(names, dest) -> None:
        """Odrzuca ścieżki bezwzględne i wychodzące poza katalog docelowy (path traversal)."""
        base = os.path.realpath(str(dest))
        for n in names:
            norm = n.replace("\\", "/")
            if norm.startswith("/") or os.path.isabs(n) or re.match(r"^[A-Za-z]:", norm):
                raise RuntimeError(f"Niebezpieczna ścieżka w archiwum: {n}")
            target = os.path.realpath(os.path.join(base, norm))
            if os.path.commonpath([base, target]) != base:
                raise RuntimeError(f"Ścieżka poza katalogiem docelowym: {n}")

    def _safe_extract(self, archive, dest, is_zip: bool) -> None:
        if is_zip:
            with zipfile.ZipFile(archive, "r") as z:
                self._check_member_names(z.namelist(), dest)
                z.extractall(dest)
        else:
            with tarfile.open(archive, "r:gz") as t:
                members = t.getmembers()
                self._check_member_names([m.name for m in members], dest)
                for m in members:
                    if m.issym() or m.islnk():
                        raise RuntimeError(f"Dowiązania w archiwum są niedozwolone: {m.name}")
                if hasattr(tarfile, "data_filter"):
                    t.extractall(dest, filter="data")
                else:
                    t.extractall(dest, members=members)

    def ensure_cli(self) -> str:
        cli = self.find_cli()
        if cli:
            return cli

        zip_name = self._archive_name()

        url = f"https://github.com/arduino/arduino-cli/releases/download/v{self.CLI_VERSION}/{zip_name}"
        zip_path = self.tools_dir / zip_name

        logger.info(f"Pobieranie Arduino CLI: {url}")

        # Najpierw oczekiwany skrót – bez niego nie instalujemy niczego.
        expected = self._expected_sha256(zip_name)

        try:
            self._download(url, zip_path)
        except Exception as e:
            try:
                zip_path.unlink()
            except Exception:
                pass
            raise RuntimeError(f"Nie udało się pobrać Arduino CLI.\n{e}") from e

        try:
            actual = self._sha256_of(zip_path)
        except Exception as e:
            raise RuntimeError(f"Nie udało się policzyć sumy SHA-256 archiwum.\n{e}") from e
        if actual != expected:
            try:
                zip_path.unlink()
            except Exception:
                logger.debug("Nie udało się usunąć archiwum po błędnej sumie", exc_info=True)
            raise RuntimeError(
                "Suma SHA-256 pobranego Arduino CLI nie zgadza się z oficjalną – plik odrzucony.\n"
                f"oczekiwano: {expected}\notrzymano:  {actual}")
        logger.info("Suma SHA-256 Arduino CLI zgodna")

        try:
            self._safe_extract(zip_path, self.tools_dir, is_zip=zip_name.endswith('.zip'))
            logger.info(f"Rozpakowano Arduino CLI do {self.tools_dir}")
        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(f"Nie udało się rozpakować Arduino CLI.\n{e}") from e

        try:
            zip_path.unlink()
            logger.debug(f"Usunięto archiwum: {zip_path}")
        except Exception:
            logger.debug("Nie udało się usunąć archiwum", exc_info=True)

        found = list(self.tools_dir.rglob("arduino-cli*"))
        if not found:
            raise RuntimeError("Pobrano Arduino CLI, ale nie znaleziono pliku!")

        if str(found[0]) != str(self.cli_path):
            try:
                if self.cli_path.exists():
                    self.cli_path.unlink()
                shutil.move(str(found[0]), str(self.cli_path))
                if not sys.platform.startswith("win"):
                    self.cli_path.chmod(0o755)
                logger.info(f"Przeniesiono arduino-cli do {self.cli_path}")
            except Exception as e:
                logger.error(f"Błąd przenoszenia: {e}")

        if not self.cli_path.exists():
            raise RuntimeError("Arduino CLI pobrane, ale nadal brak pliku!")

        logger.info("Arduino CLI gotowe do użycia")
        return str(self.cli_path)

    def run(self, args: List[str], timeout: int = 600) -> Tuple[int, str]:
        cli = self.ensure_cli()
        cmd = [cli] + args

        logger.info("CLI RUN: " + " ".join(cmd))
        self.last_command = " ".join(cmd)
        self.last_args = list(args)

        env = os.environ.copy()
        try:
            env.update(_get_proxy_env())
        except Exception:
            swallow('arduino_cli')

        try:
            p = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="ignore",
                env=env
            )
            stdout = p.stdout or ""
            stderr = p.stderr or ""
            out = stdout + ("\n" if stdout and stderr else "") + stderr
            self.last_returncode = p.returncode
            self.last_stdout = stdout
            self.last_stderr = stderr
            self.last_output = out
            self.last_failure_kind = classify_cli_failure(out) if p.returncode != 0 else None
            logger.debug(f"CLI zwrócił kod: {p.returncode}")
            return p.returncode, out
        except subprocess.TimeoutExpired:
            self.last_returncode = 1
            self.last_stdout = ""
            self.last_stderr = "ERROR: Timeout podczas uruchamiania arduino-cli"
            self.last_output = self.last_stderr
            self.last_failure_kind = "network_timeout"
            logger.error("Timeout arduino-cli")
            return 1, self.last_output
        except Exception as e:
            self.last_returncode = 1
            self.last_stdout = ""
            self.last_stderr = f"ERROR: Nie udało się uruchomić arduino-cli: {e}"
            self.last_output = self.last_stderr
            self.last_failure_kind = "execution_error"
            logger.error(f"Błąd uruchamiania arduino-cli: {e}")
            return 1, self.last_output
   
    def run_stream(self, args: List[str], on_line: Callable, timeout: int = 600) -> int:
        cli = self.ensure_cli()
        cmd = [cli] + args

        env = os.environ.copy()
        try:
            env.update(_get_proxy_env())
        except Exception:
            swallow('arduino_cli')

        logger.info(f"CLI STREAM: {' '.join(cmd)}")
       
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                bufsize=1,
                universal_newlines=True
            )
           
            # FIX36: watchdog – wcześniej timeout działał dopiero po zamknięciu
            # stdout, więc zawieszony arduino-cli blokował kompilację na zawsze.
            timed_out = {"v": False}

            def _kill():
                timed_out["v"] = True
                try:
                    process.kill()
                except Exception:
                    swallow('arduino_cli')

            watchdog = threading.Timer(timeout, _kill)
            watchdog.daemon = True
            watchdog.start()
            line_count = 0
            try:
                for line in iter(process.stdout.readline, ''):
                    if line:
                        line = line.rstrip('\n\r')
                        on_line(line)
                        line_count += 1
                process.stdout.close()
                returncode = process.wait(timeout=30)
            finally:
                watchdog.cancel()
            if timed_out["v"]:
                on_line(f"⏱️ Przekroczono limit czasu ({timeout} s) – arduino-cli zatrzymany.")
                logger.error("Timeout podczas streamingu CLI (watchdog)")
                return -1
            logger.info(f"CLI STREAM zakończony, kod: {returncode}, linii: {line_count}")
            return returncode
           
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            logger.error("Timeout podczas streamingu CLI")
            on_line("ERROR: Przekroczono timeout operacji")
            return 1
        except Exception as e:
            logger.error(f"Błąd streamingu CLI: {e}")
            on_line(f"ERROR: {e}")
            return 1

    @staticmethod
    def _core_id_from_fqbn(fqbn: str) -> str:
        parts = (fqbn or "").split(":")
        if len(parts) >= 2:
            return f"{parts[0]}:{parts[1]}"
        return fqbn or ""

    @staticmethod
    def _needs_additional_url(core_id: str) -> Optional[str]:
        core_id = (core_id or "").strip().lower()
        if core_id == "esp32:esp32":
            return "https://espressif.github.io/arduino-esp32/package_esp32_index.json"
        return None

    def _run_simple(self, args: list, timeout: int = 1800) -> tuple[int, str]:
        cli = self.ensure_cli()
        cmd = [cli, *args]

        env = os.environ.copy()
        try:
            env.update(_get_proxy_env())
        except Exception:
            swallow('arduino_cli')

        try:
            p = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding="utf-8",
                errors="replace",
                env=env
            )
            stdout = p.stdout or ""
            stderr = p.stderr or ""
            out = stdout + ("\n" if stdout and stderr else "") + stderr

            self.last_command = " ".join(cmd)
            self.last_args = list(args)
            self.last_returncode = int(p.returncode)
            self.last_stdout = stdout
            self.last_stderr = stderr
            self.last_output = out
            self.last_failure_kind = classify_cli_failure(out) if p.returncode != 0 else None

            logger.debug(f"CLI simple: {args[:3]}... -> kod {p.returncode}")
            if p.returncode != 0:
                logger.error(format_cli_diagnostic(
                    command=self.last_command,
                    returncode=int(p.returncode),
                    stdout=stdout,
                    stderr=stderr,
                ))
            return int(p.returncode), out
        except Exception as e:
            msg = f"[PYTHON ERROR] {e}"
            self.last_command = " ".join(cmd)
            self.last_args = list(args)
            self.last_returncode = 1
            self.last_stdout = ""
            self.last_stderr = msg
            self.last_output = msg
            self.last_failure_kind = "execution_error"
            logger.error(f"Błąd CLI simple: {e}")
            return 1, msg

    def _ensure_config_urls(self, url: str) -> None:
        if not url:
            return
        logger.info(f"Ustawiam dodatkowy URL: {url}")
        rc, _ = self._run_simple(["config", "add", "board_manager.additional_urls", url], timeout=120)
        if rc != 0:
            self._run_simple(["config", "set", "board_manager.additional_urls", url], timeout=120)

    def is_core_installed(self, core_id: str) -> bool:
        core_id = (core_id or "").strip()
        if not core_id:
            return False

        rc, out = self._run_simple(["core", "list", "--format", "json"], timeout=120)
        if rc == 0 and out:
            try:
                data = json.loads(out)
                # Nowsze arduino-cli: {"platforms": [...]}; starsze: sama lista.
                rows = data.get("platforms") if isinstance(data, dict) else data
                for row in rows or []:
                    if not isinstance(row, dict):
                        continue
                    pkg = str(row.get("ID") or row.get("id") or row.get("platform") or "").strip()
                    if pkg == core_id:
                        return True
            except Exception:
                swallow('arduino_cli')

        rc, out = self._run_simple(["core", "list"], timeout=120)
        if rc == 0:
            return core_id in out
        return False

    def ensure_core_ready(self, fqbn: str, *, log_cb=None) -> tuple[bool, str]:
        diag: list[str] = []

        def _log(msg: str):
            diag.append(msg)
            if callable(log_cb):
                try:
                    log_cb(msg)
                except Exception:
                    swallow('arduino_cli')

        core_id = self._core_id_from_fqbn(fqbn)
        if not core_id:
            return False, "Brak FQBN – nie wiem jaki core zainstalować."

        url = self._needs_additional_url(core_id)
        if url:
            _log(f"[BOOT] Ustawiam dodatkowy URL dla core {core_id}: {url}")
            self._ensure_config_urls(url)

        if self.is_core_installed(core_id):
            _log(f"[BOOT] Core już zainstalowany: {core_id}")
            return True, "\n".join(diag)

        _log("[BOOT] Aktualizuję index (core)...")
        rc, out = self._run_simple(["core", "update-index"], timeout=1800)
        if rc != 0:
            _log(out)
            _log(format_cli_failure_summary(out, rc))
            _log("⚠️ Nie udało się pobrać indeksu core")

        _log("[BOOT] Aktualizuję index (libraries)...")
        rc2, out2 = self._run_simple(["lib", "update-index"], timeout=1800)
        if rc2 != 0:
            _log(out2)
            _log(format_cli_failure_summary(out2, rc2))
            _log("⚠️ Nie udało się pobrać indeksu bibliotek")

        if not self.is_core_installed(core_id):
            _log(f"[BOOT] Instaluję core: {core_id}...")
            rc3, out3 = self._run_simple(["core", "install", core_id], timeout=3600)
            if rc3 != 0:
                _log(out3)
                _log(format_cli_failure_summary(out3, rc3))
                _log("❌ Instalacja core nie powiodła się.")
                return False, "\n".join(diag)

        _log(f"[BOOT] OK – core gotowy: {core_id}")
        return True, "\n".join(diag)


# ============================================================================
# ANALIZATOR KODU (bez zmian)
# ============================================================================

def parse_arduino_cli_output(output: str) -> Tuple[List[CompileIssue], str]:
    issues: List[CompileIssue] = []
    cleaned_lines = []

    rx = re.compile(r"^(.*?):(\d+):(\d+):\s*(fatal error|error|warning|note):\s*(.*)$")

    for raw in output.splitlines():
        line = raw.rstrip()
        cleaned_lines.append(line)

        m = rx.match(line)
        if not m:
            continue

        file_path = m.group(1).strip()
        ln = int(m.group(2))
        col = int(m.group(3))
        sev = m.group(4).strip()
        msg = m.group(5).strip()

        if sev == "fatal error":
            sev = "error"

        issues.append(CompileIssue(
            file=file_path,
            line=ln,
            col=col,
            severity=sev,
            message=msg
        ))

    return issues, "\n".join(cleaned_lines)