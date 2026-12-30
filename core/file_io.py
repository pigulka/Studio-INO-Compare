# -*- coding: utf-8 -*-
"""
Bezpieczny odczyt/zapis plików tekstowych szkiców (FIX31).

Zasady:
- odczyt NIGDY nie gubi znaków: próbujemy UTF-8 (także z BOM), potem cp1250
  (typowe dla starszych szkiców z polskimi komentarzami), na końcu latin-1,
  które dekoduje każdy bajt bez strat,
- zapamiętujemy kodowanie, BOM i styl końca linii (LF / CRLF), żeby zapis
  odtworzył plik w tym samym formacie,
- błąd odczytu jest zgłaszany wyjątkiem, a nie maskowany pustym tekstem
  (pusty tekst + Ctrl+S = skasowany plik),
- zapis jest atomowy (plik tymczasowy + os.replace).
"""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from typing import Optional

# Kolejność ma znaczenie: UTF-8 jest ścisły (błędne sekwencje odrzuca),
# cp1250 pokrywa polskie znaki z Windows, latin-1 nigdy nie zawodzi.
CANDIDATE_ENCODINGS = ("utf-8", "cp1250", "latin-1")

MAX_TEXT_FILE_BYTES = 20 * 1024 * 1024  # 20 MB – szkic Arduino nigdy nie jest większy
MAX_COMPARE_BYTES = 5 * 1024 * 1024     # FIX43: porównanie dwóch plików (diff jest kwadratowy)
MAX_AI_FILE_BYTES = 512 * 1024          # FIX43: plik wczytywany do zapytania AI


@dataclass
class TextFile:
    text: str               # treść z końcami linii znormalizowanymi do "\n"
    encoding: str = "utf-8"
    newline: str = "\n"     # "\n" albo "\r\n"
    bom: bool = False


def detect_newline(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    return "\r\n" if crlf > lf else "\n"


def decode_bytes(raw: bytes) -> TextFile:
    bom = raw.startswith(b"\xef\xbb\xbf")
    if bom:
        raw = raw[3:]

    text: Optional[str] = None
    used = "utf-8"
    for enc in CANDIDATE_ENCODINGS:
        try:
            text = raw.decode(enc)  # tryb ścisły – bez errors="ignore"
            used = enc
            break
        except UnicodeDecodeError:
            continue
    assert text is not None  # latin-1 dekoduje wszystko

    newline = detect_newline(text)
    text = text.replace("\r\n", "\n")
    return TextFile(text=text, encoding=used, newline=newline, bom=bom)


def read_text_file(path: str, max_bytes: Optional[int] = None) -> TextFile:
    """Wczytuje plik tekstowy. Rzuca OSError/ValueError przy problemie.

    `max_bytes` – opcjonalny, niższy limit rozmiaru (np. dla porównania lub AI).
    """
    size = os.path.getsize(path)
    limit = min(MAX_TEXT_FILE_BYTES, max_bytes) if max_bytes else MAX_TEXT_FILE_BYTES
    if size > limit:
        raise ValueError(f"Plik jest za duży ({size // 1024} KB, limit {limit // 1024} KB): {path}")
    with open(path, "rb") as f:
        raw = f.read()
    if b"\x00" in raw[:8192]:
        raise ValueError(f"Plik wygląda na binarny: {path}")
    return decode_bytes(raw)


def encode_text(text: str, encoding: str = "utf-8", newline: str = "\n",
                bom: bool = False) -> tuple[bytes, str]:
    """
    Koduje tekst do zapisu. Zwraca (bajty, faktyczne_kodowanie).
    Jeśli tekst ma znaki spoza oryginalnego kodowania (np. emoji w pliku
    cp1250), przechodzimy na UTF-8 zamiast gubić znaki.
    """
    body = text.replace("\r\n", "\n")
    if newline == "\r\n":
        body = body.replace("\n", "\r\n")

    enc = encoding or "utf-8"
    try:
        data = body.encode(enc)
    except (UnicodeEncodeError, LookupError):
        enc = "utf-8"
        data = body.encode(enc)

    if bom and enc.replace("-", "").lower() == "utf8":
        data = b"\xef\xbb\xbf" + data
    return data, enc


def atomic_write_bytes(path: str, data: bytes) -> None:
    folder = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".~", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        try:
            if os.path.exists(path):
                os.chmod(tmp, os.stat(path).st_mode & 0o7777)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_text_file(path: str, text: str, encoding: str = "utf-8",
                    newline: str = "\n", bom: bool = False) -> str:
    """Zapis atomowy z zachowaniem formatu. Zwraca użyte kodowanie."""
    data, used = encode_text(text, encoding, newline, bom)
    atomic_write_bytes(path, data)
    return used


def load_code(path: str) -> str:
    """Zgodność wsteczna: zwraca samą treść. Rzuca wyjątek przy błędzie."""
    return read_text_file(path).text
