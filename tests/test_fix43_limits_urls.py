#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX43: limity rozmiaru plików (porównanie, AI), tylko http/https dla adresów AI,
przycinanie załączników AI, ochrona argumentu portu esptool.
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


from core.ai.http_json import request_json  # noqa: E402
from core.ai.privacy import MAX_ATTACH_CHARS, clip_attachment  # noqa: E402
from core.file_io import MAX_AI_FILE_BYTES, MAX_COMPARE_BYTES, read_text_file  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="fix43_"))

print("[1] limity rozmiaru plików")
small = tmp / "a.ino"
small.write_bytes("void setup(){} // zażółć\n".encode("utf-8"))
check("zażółć" in read_text_file(str(small), max_bytes=MAX_AI_FILE_BYTES).text, "mały plik wczytany")
cp = tmp / "cp1250.ino"
cp.write_bytes("// zażółć gęślą jaźń\n".encode("cp1250"))
check("gęślą" in read_text_file(str(cp), max_bytes=MAX_COMPARE_BYTES).text, "cp1250 w porównaniu nie gubi znaków")
big = tmp / "big.txt"
big.write_bytes(b"x" * (MAX_AI_FILE_BYTES + 10))
try:
    read_text_file(str(big), max_bytes=MAX_AI_FILE_BYTES)
    check(False, "plik ponad limit AI powinien być odrzucony")
except ValueError as e:
    check("limit" in str(e), "plik ponad limit AI odrzucony z czytelnym komunikatem")
check(len(read_text_file(str(big)).text) == MAX_AI_FILE_BYTES + 10, "bez max_bytes obowiązuje zwykły limit 20 MB")

print("[2] załączniki AI")
check(clip_attachment("abc") == "abc", "krótki załącznik bez zmian")
long = "y" * (MAX_ATTACH_CHARS + 500)
cl = clip_attachment(long)
check(cl.startswith("y" * 100) and "ucięto 500" in cl and len(cl) < MAX_ATTACH_CHARS + 200, "długi załącznik przycięty z adnotacją")

print("[3] schemat adresu")
for bad in ("file:///etc/passwd", "ftp://example.com/x", "gopher://x", "//host/path", "", "javascript:1"):
    try:
        request_json(bad, timeout=1)
        check(False, f"{bad!r} powinien zostać odrzucony")
    except ConnectionError as e:
        check("http" in str(e), f"odrzucony adres {bad!r}")
try:
    request_json("http://127.0.0.1:9/", timeout=1)
except ConnectionError as e:
    check("Niedozwolony" not in str(e), "http przechodzi walidację (błąd dopiero z połączenia)")

print("[4] esptool: port z myślnikiem")
lines = (ROOT / "ui/mixins/board_mixin.py").read_text(encoding="utf-8").splitlines()
calls = [i for i, l in enumerate(lines) if '"--port", port' in l]
check(len(calls) == 2, "w pliku są dwa wywołania esptool z --port")
for i in calls:
    check(any('startswith("-")' in l for l in lines[max(0, i - 12):i]),
          f"wywołanie esptool (linia {i + 1}) poprzedza odrzucenie portu zaczynającego się od '-'")
print("RESULT: FIX43 = PASS")
