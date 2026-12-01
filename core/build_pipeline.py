# -*- coding: utf-8 -*-
"""
Potok kompilacji i uploadu bez GUI (FIX39).

Dotąd ta logika była wpleciona w metody Tkintera (`upload_current` miało ~360 linii),
więc nie dało się jej przetestować bez okna. Tutaj są same kroki:

    bootstrap core → compile → (upload)

Każdy krok dostaje `cli` (ArduinoCLIManager albo FakeCLI w testach) i `out(line)` –
funkcję, która pokazuje linię użytkownikowi. Wynik to zwykłe dataclassy.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from cli.arduino_cli import classify_cli_failure, cli_failure_label
from core.parsers import parse_arduino_cli_output
from core.utils import strip_ansi

log = logging.getLogger("ArduinoEditor")

Out = Callable[[str], None]

INFRA_FAILURES = {
    "network_timeout", "missing_index", "missing_core",
    "missing_discovery_tool", "execution_error", "cli_error",
}


# ---------------------------------------------------------------------------
# Dekoracja linii (emoji) i liczniki
# ---------------------------------------------------------------------------

def decorate_compile_line(line: str) -> str:
    lo = line.lower()
    if line.startswith("In file included from"):
        return f"📄 {line}"
    if "fatal error:" in lo:
        return f"💀 {line}"
    if "error:" in lo:
        return f"❌ {line}"
    if "warning:" in lo:
        return f"⚠️ {line}"
    return line


def decorate_upload_line(line: str) -> str:
    lo = line.lower()
    if "uploading" in line:
        return f"📤 {line}"
    if "writing" in lo:
        return f"💾 {line}"
    if "reading" in lo:
        return f"📖 {line}"
    if "error:" in lo or "failed" in lo:
        return f"❌ {line}"
    if "success" in lo:
        return f"✅ {line}"
    return line


def is_esp32_chip_mismatch(upload_lines: List[str]) -> bool:
    text = "\n".join(upload_lines).lower()
    return "this chip is esp32" in text and "not esp32" in text


def compose_log(header_lines: List[str], compile_lines: Optional[List[str]] = None,
                upload_lines: Optional[List[str]] = None, tail_lines: Optional[List[str]] = None,
                strip: bool = False) -> str:
    nl = "\n"
    parts = [nl.join(header_lines), nl]
    if compile_lines is not None:
        parts += ["=== KOMPILACJA ===", nl, nl.join(compile_lines), nl]
    if upload_lines is not None:
        parts += ["=== UPLOAD ===", nl, nl.join(upload_lines), nl]
    if tail_lines:
        parts.append(nl.join(tail_lines))
    text = "".join(parts)
    return strip_ansi(text) if strip else text


# ---------------------------------------------------------------------------
# Wyniki
# ---------------------------------------------------------------------------

@dataclass
class CompileOutcome:
    code: int = 0
    lines: List[str] = field(default_factory=list)
    warnings: int = 0
    errors: int = 0
    issues: list = field(default_factory=list)
    duration: float = 0.0
    bootstrap_ok: bool = True
    bootstrap_diag: str = ""
    failure_kind: str = ""
    failure_label: str = ""
    infrastructure_failure: bool = False

    @property
    def ok(self) -> bool:
        return self.code == 0


@dataclass
class UploadOutcome:
    code: int = 0
    lines: List[str] = field(default_factory=list)
    errors: int = 0
    duration: float = 0.0

    @property
    def ok(self) -> bool:
        return self.code == 0


# ---------------------------------------------------------------------------
# Kroki
# ---------------------------------------------------------------------------

def bootstrap_core(cli, fqbn: str, out: Out):
    """Zwraca (ok, diag). Błąd bootstrapu nie przerywa – kompilacja i tak ruszy."""
    out("🔄 Sprawdzanie i instalacja core (jeśli potrzebne)...")
    ok, diag = True, ""
    try:
        ok_boot, boot_diag = cli.ensure_core_ready(fqbn)
        ok, diag = bool(ok_boot), boot_diag or ""
        for line in diag.split("\n"):
            if line.strip():
                out(f"   {line}")
    except Exception as ex:
        ok, diag = False, f"Błąd bootstrapu: {ex}"
        out(f"⚠️ Błąd bootstrapu: {ex}")
    out("")
    return ok, diag


def run_compile(cli, fqbn: str, target: str, out: Out,
                banner: str = "🔨 Rozpoczynanie kompilacji...",
                bootstrap: Optional[tuple] = None) -> CompileOutcome:
    """Bootstrap (chyba że podano gotowy wynik) + compile --verbose."""
    t0 = time.time()
    res = CompileOutcome()
    if bootstrap is None:
        res.bootstrap_ok, res.bootstrap_diag = bootstrap_core(cli, fqbn, out)
    else:
        res.bootstrap_ok, res.bootstrap_diag = bootstrap
    out(banner)
    out("-" * 60)

    def on_line(line: str):
        res.lines.append(line)
        lo = line.lower()
        if "warning:" in lo:
            res.warnings += 1
        if "fatal error:" in lo or "error:" in lo:
            res.errors += 1
        out(decorate_compile_line(line))

    res.code = cli.run_stream(["compile", "--fqbn", fqbn, target, "--verbose"], on_line=on_line)
    res.duration = time.time() - t0
    try:
        res.issues, _ = parse_arduino_cli_output(strip_ansi("\n".join(res.lines)))
    except Exception:
        log.debug("parse_arduino_cli_output nieudane", exc_info=True)
        res.issues = []
    if res.code != 0:
        text = "\n".join(filter(None, [res.bootstrap_diag, "\n".join(res.lines)]))
        res.failure_kind = classify_cli_failure(text)
        res.failure_label = cli_failure_label(res.failure_kind)
        res.infrastructure_failure = res.failure_kind in INFRA_FAILURES
    return res


def run_upload(cli, fqbn: str, port: str, target: str, out: Out, timeout: int = 900) -> UploadOutcome:
    t0 = time.time()
    res = UploadOutcome()
    out("📤 Rozpoczynanie uploadu...")
    out("-" * 60)

    def on_line(line: str):
        res.lines.append(line)
        lo = line.lower()
        if "error:" in lo or "failed" in lo:
            res.errors += 1
        out(decorate_upload_line(line))

    res.code = cli.run_stream(["upload", "-p", port, "--fqbn", fqbn, target, "--verbose"],
                              on_line=on_line, timeout=timeout)
    res.duration = time.time() - t0
    return res
