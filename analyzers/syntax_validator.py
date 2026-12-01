#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
analyzers/syntax_validator.py
============================

Wersja z działającą walidacją pinów dla:
- UNO / NANO / MEGA / ESP32

Ważne:
- Zachowuje API oczekiwane przez AnalysisPanel:
    - ValidationError
    - SyntaxValidator.validate(code, fqbn=None) -> bool
    - self.errors / self.warnings

Pin-check działa tylko dla LITERAŁÓW:
- pinMode(13, OUTPUT)
- digitalWrite(999, HIGH)
- analogRead(A0)
- ledcAttachPin(GPIO_NUM_25, ...)
Nie waliduje: pinMode(PIN_LED, OUTPUT) (bo to wymaga parsera/preprocesora).
"""

from __future__ import annotations

from core.safe import swallow
import re
import logging
from dataclasses import dataclass
from typing import List, Optional, Tuple

from core.board_pin_db import BoardPinDatabase

logger = logging.getLogger("ArduinoEditor")


@dataclass
class ValidationError:
    line: int
    message: str
    level: str = "warning"  # "error" | "warning"

    def __str__(self) -> str:
        return f"[{self.level}] L{self.line}: {self.message}"


class SyntaxValidator:
    def __init__(self) -> None:
        self.errors: List[ValidationError] = []
        self.warnings: List[ValidationError] = []
        self.fqbn: str = "esp32:esp32:esp32"

    def validate(self, code: str, fqbn: str = None) -> bool:
        self.errors = []
        self.warnings = []

        self.fqbn = fqbn or self.fqbn or "esp32:esp32:esp32"
        lines = code.splitlines()

        self._check_braces(code)
        self._check_setup_loop(code)
        self._check_semicolons(lines)
        self._check_common_mistakes(lines)

        # pin validation
        self._check_pins(code, self.fqbn)

        try:
            logger.info(f"Walidacja: {len(self.errors)} błędów, {len(self.warnings)} ostrzeżeń")
        except Exception:
            swallow('syntax_validator')

        return len(self.errors) == 0

    # ------------------------------------------------------------------
    # Braces / structure
    # ------------------------------------------------------------------
    def _check_braces(self, code: str) -> None:
        stack: List[Tuple[str, int]] = []
        pairs = {'{': '}', '(': ')', '[': ']'}
        line_num = 1

        in_string = False
        in_comment_block = False
        i = 0

        while i < len(code):
            ch = code[i]

            if ch == '"' and not in_comment_block:
                if i == 0 or code[i - 1] != '\\':
                    in_string = not in_string

            if not in_string:
                if code[i:i+2] == "//":
                    while i < len(code) and code[i] != "\n":
                        i += 1
                    continue
                if code[i:i+2] == "/*":
                    in_comment_block = True
                    i += 2
                    continue
                if code[i:i+2] == "*/":
                    in_comment_block = False
                    i += 2
                    continue

            if ch == "\n":
                line_num += 1

            if not in_string and not in_comment_block:
                if ch in pairs:
                    stack.append((ch, line_num))
                elif ch in pairs.values():
                    if not stack:
                        self.errors.append(ValidationError(line_num, f"Nadmiarowy nawias zamykający '{ch}'", "error"))
                    else:
                        opening, open_line = stack.pop()
                        if pairs[opening] != ch:
                            self.errors.append(ValidationError(
                                line_num,
                                f"Niezgodność nawiasów: '{opening}' (linia {open_line}) i '{ch}'",
                                "error"
                            ))
            i += 1

        for opening, ln in stack:
            self.errors.append(ValidationError(ln, f"Brak zamknięcia dla '{opening}'", "error"))

    def _check_setup_loop(self, code: str) -> None:
        if not re.search(r"\bvoid\s+setup\s*\(\s*\)\s*{", code):
            self.errors.append(ValidationError(0, "Brak funkcji setup()", "error"))
        if not re.search(r"\bvoid\s+loop\s*\(\s*\)\s*{", code):
            self.errors.append(ValidationError(0, "Brak funkcji loop()", "error"))

    # ------------------------------------------------------------------
    # Semicolons & common mistakes (twoje dotychczasowe heurystyki)
    # ------------------------------------------------------------------
    @staticmethod
    def _strip_inline_comment(line: str) -> str:
        return line.split("//", 1)[0] if "//" in line else line

    @staticmethod
    def _strip_block_comments_single_line(line: str) -> str:
        return re.sub(r"/\*.*?\*/", "", line)

    @staticmethod
    def _is_control_statement(stripped: str) -> bool:
        return bool(re.match(r"^(if|else|for|while|switch|case|default)\b", stripped))

    @staticmethod
    def _looks_like_function_signature(stripped: str) -> bool:
        if "(" in stripped and ")" in stripped:
            if stripped.endswith(")") or stripped.endswith("){") or stripped.endswith(") {"):
                return True
        return False

    @staticmethod
    def _extract_condition(line: str) -> Optional[str]:
        m = re.search(r"\b(if|while)\s*\(", line)
        if not m:
            return None
        start = m.end() - 1
        depth = 0
        cond_chars = []
        for i in range(start, len(line)):
            ch = line[i]
            if ch == "(":
                depth += 1
                if depth == 1:
                    continue
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return "".join(cond_chars).strip()
            if depth >= 1:
                cond_chars.append(ch)
        return None

    @staticmethod
    def _has_suspicious_single_equals(expr: str) -> bool:
        expr = re.sub(r'"([^"\\]|\\.)*"', '""', expr)
        expr = re.sub(r"'([^'\\]|\\.)*'", "''", expr)
        return bool(re.search(r"(?<![=!<>+\-*/%&|^])=(?![=])", expr))

    def _check_semicolons(self, lines: List[str]) -> None:
        for ln, raw in enumerate(lines, 1):
            line = self._strip_block_comments_single_line(raw)
            line = self._strip_inline_comment(line)
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped in ("{", "}", "};"):
                continue
            if self._is_control_statement(stripped) or self._looks_like_function_signature(stripped):
                continue
            if stripped.endswith(";") or stripped.endswith("{") or stripped.endswith("}") or stripped.endswith(","):
                continue
            if stripped.endswith("("):
                continue
            if re.search(r"(=|\+|-|\*|/|%|&|\||\^|<<|>>|&&|\|\|)\s*$", stripped):
                continue
            if stripped.endswith(":") or stripped.endswith(".") or stripped.endswith("->"):
                continue
            looks_like_statement = ("=" in stripped) or stripped.startswith("return") or re.search(r"\w+\s*\(.*\)$", stripped)
            if looks_like_statement:
                self.warnings.append(ValidationError(ln, "Możliwy brak średnika", "warning"))

    def _check_common_mistakes(self, lines: List[str]) -> None:
        for ln, raw in enumerate(lines, 1):
            line = self._strip_inline_comment(raw)
            cond = self._extract_condition(line)
            if cond and self._has_suspicious_single_equals(cond):
                self.warnings.append(ValidationError(ln, "Możliwe użycie '=' zamiast '==' w warunku", "warning"))
            if re.search(r"\bdelay\s*\(\s*\)", line):
                self.errors.append(ValidationError(ln, "delay() wymaga argumentu", "error"))
            m = re.search(r"\bpinMode\s*\(\s*[^,]+,\s*(\w+)\s*\)", line)
            if m:
                mode = m.group(1)
                if mode not in ("INPUT", "OUTPUT", "INPUT_PULLUP"):
                    self.errors.append(ValidationError(ln, f"Nieprawidłowy tryb pinMode: {mode}", "error"))

    # ------------------------------------------------------------------
    # PIN VALIDATION (klucz)
    # ------------------------------------------------------------------
    def _check_pins(self, code: str, fqbn: str) -> None:
        """
        1) pinMode(<pin>, <mode>)
        2) digitalWrite/digitalRead/analogWrite/analogRead/ledcAttachPin(<pin>, ...)
        """
        # usuń komentarze blokowe żeby regex nie łapał śmieci
        cleaned = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
        # NIE usuwamy // w całości, bo wtedy psuje się numeracja linii; regex i tak ignoruje w wielu przypadkach.

        # pinMode(pin, mode)
        pinmode_re = re.compile(r"\bpinMode\s*\(\s*([^,\)\n]+)\s*,\s*([^\)\n]+)\)", re.M)
        for m in pinmode_re.finditer(cleaned):
            pin_tok = (m.group(1) or "").strip()
            mode_tok = (m.group(2) or "").strip()

            gpio = BoardPinDatabase.normalize_pin_token(fqbn, pin_tok)
            if gpio is None:
                continue  # zmienna / wyrażenie

            ok, msg, level = BoardPinDatabase.validate_gpio(fqbn, gpio, mode_tok)
            ln = cleaned[:m.start()].count("\n") + 1

            if not ok or level == "error":
                self.errors.append(ValidationError(ln, msg, "error"))
            elif level == "warning":
                self.warnings.append(ValidationError(ln, msg, "warning"))

        # inne wywołania z pinem jako 1. argument
        call_re = re.compile(r"\b(digitalWrite|digitalRead|analogWrite|analogRead|ledcAttachPin)\s*\(\s*([^,\)\n]+)", re.M)
        for m in call_re.finditer(cleaned):
            pin_tok = (m.group(2) or "").strip()
            gpio = BoardPinDatabase.normalize_pin_token(fqbn, pin_tok)
            if gpio is None:
                continue

            ok, msg, level = BoardPinDatabase.validate_gpio(fqbn, gpio, None)
            ln = cleaned[:m.start()].count("\n") + 1

            if not ok or level == "error":
                self.errors.append(ValidationError(ln, msg, "error"))
            elif level == "warning":
                # unikaj duplikatów
                if not any((w.line == ln and w.message == msg) for w in self.warnings):
                    self.warnings.append(ValidationError(ln, msg, "warning"))
