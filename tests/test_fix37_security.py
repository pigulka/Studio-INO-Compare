#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX37 – bezpieczeństwo:
- klucz API: zmienna środowiskowa > magazyn poświadczeń > settings.json,
- migracja jawnego klucza do magazynu i wyczyszczenie settings.json,
- fallback, gdy magazyn jest niedostępny,
- arduino-cli: odrzucenie błędnej sumy SHA-256 i archiwów z path traversal,
- log rotowany (2 MB x 3), poziom INFO,
- w kodzie nie zostały gołe `except:`.
"""
import io
import logging
import os
import re
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TMP_HOME = tempfile.mkdtemp(prefix="sic_home_")
os.environ["HOME"] = TMP_HOME
os.environ["USERPROFILE"] = TMP_HOME
os.environ.pop("STUDIOINO_DEBUG", None)
os.environ.pop("OPENAI_API_KEY", None)


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


class FakeKeyring:
    def __init__(self):
        self.store = {}

    def get_password(self, s, n):
        return self.store.get((s, n))

    def set_password(self, s, n, v):
        self.store[(s, n)] = v

    def delete_password(self, s, n):
        self.store.pop((s, n), None)


class BrokenKeyring(FakeKeyring):
    def get_password(self, s, n):
        raise RuntimeError("magazyn zablokowany")

    def set_password(self, s, n, v):
        raise RuntimeError("magazyn zablokowany")


def test_secrets():
    from core import secrets
    kr = FakeKeyring()
    secrets._keyring_override = kr
    data = {"openai_api_key": "sk-plain-1234567890"}
    # migracja
    v = secrets.get_secret("openai_api_key", data)
    check(v == "sk-plain-1234567890", "odczyt zwraca klucz po migracji")
    check(data["openai_api_key"] == "", "settings.json wyczyszczony po migracji")
    check(kr.store[(secrets.SERVICE, "openai_api_key")] == "sk-plain-1234567890", "klucz trafił do magazynu")
    check(data.get("_secrets_migrated") is True, "ustawiona flaga migracji")
    # zmienna środowiskowa ma pierwszeństwo
    os.environ["OPENAI_API_KEY"] = "sk-from-env"
    check(secrets.get_secret("openai_api_key", data) == "sk-from-env", "zmienna środowiskowa ma priorytet")
    del os.environ["OPENAI_API_KEY"]
    # zapis przez set_secret nie zostawia jawnego tekstu
    where = secrets.set_secret("openai_api_key", "sk-new-abcdefgh", data)
    check(data["openai_api_key"] == "" and "magazyn" in where, "set_secret nie zapisuje jawnego tekstu")
    check(secrets.get_secret("openai_api_key", data) == "sk-new-abcdefgh", "odczyt nowego klucza")
    # pusty klucz usuwa wpis
    secrets.set_secret("openai_api_key", "", data)
    check(secrets.get_secret("openai_api_key", data) == "", "pusty klucz usuwa wpis")
    # uszkodzony magazyn → fallback do settings.json
    secrets._keyring_override = BrokenKeyring()
    data2 = {}
    where = secrets.set_secret("openai_api_key", "sk-fallback-xyz", data2)
    check(data2["openai_api_key"] == "sk-fallback-xyz" and "jawny" in where, "fallback do settings.json przy awarii magazynu")
    check(secrets.get_secret("openai_api_key", data2) == "sk-fallback-xyz", "odczyt z fallbacku")
    secrets._keyring_override = None
    check(secrets.mask("sk-abcdefgh1234") == "sk-a…1234", "maskowanie klucza")


def test_settings_manager_never_writes_key():
    from core import secrets
    from core.config import SettingsManager
    secrets._keyring_override = FakeKeyring()
    sm = SettingsManager()
    sm.set("openai_api_key", "sk-secret-0000000000")
    sm.save(force=True)
    raw = Path(sm.settings_file).read_text(encoding="utf-8") if hasattr(sm, "settings_file") else ""
    if not raw:
        from core.config import Config
        raw = Path(Config.SETTINGS_FILE).read_text(encoding="utf-8")
    check("sk-secret-0000000000" not in raw, "klucz nie trafia do settings.json")
    check(sm.get("openai_api_key") == "sk-secret-0000000000", "SettingsManager.get zwraca klucz z magazynu")
    secrets._keyring_override = None


def _make_cli(tools):
    from cli.arduino_cli import ArduinoCLIManager
    cli = ArduinoCLIManager.__new__(ArduinoCLIManager)
    cli.tools_dir = Path(tools)
    cli.cli_path = cli.tools_dir / "arduino-cli"
    cli.find_cli = lambda: None
    return cli


def test_archive_safety():
    tools = Path(tempfile.mkdtemp(prefix="sic_tools_"))
    cli = _make_cli(tools)
    # zip z ..
    zp = tools / "evil.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("../../evil.txt", "x")
    try:
        cli._safe_extract(zp, tools / "out", is_zip=True)
        check(False, "zip z '..' powinien być odrzucony")
    except RuntimeError:
        check(True, "zip z path traversal odrzucony")
    check(not (tools.parent / "evil.txt").exists(), "plik nie wyszedł poza katalog")
    # zip ze ścieżką bezwzględną
    zp2 = tools / "abs.zip"
    with zipfile.ZipFile(zp2, "w") as z:
        z.writestr("/tmp/sic_abs.txt", "x")
    try:
        cli._safe_extract(zp2, tools / "out", is_zip=True)
        check(False, "ścieżka bezwzględna powinna być odrzucona")
    except RuntimeError:
        check(True, "zip ze ścieżką bezwzględną odrzucony")
    # tar z dowiązaniem
    tp = tools / "link.tar.gz"
    with tarfile.open(tp, "w:gz") as t:
        ti = tarfile.TarInfo("arduino-cli")
        ti.type = tarfile.SYMTYPE
        ti.linkname = "/etc/passwd"
        t.addfile(ti)
    try:
        cli._safe_extract(tp, tools / "out2", is_zip=False)
        check(False, "dowiązanie w tar powinno być odrzucone")
    except RuntimeError:
        check(True, "tar z dowiązaniem odrzucony")
    # poprawny tar
    tp2 = tools / "ok.tar.gz"
    with tarfile.open(tp2, "w:gz") as t:
        data = b"#!/bin/sh\n"
        ti = tarfile.TarInfo("arduino-cli")
        ti.size = len(data)
        t.addfile(ti, io.BytesIO(data))
    cli._safe_extract(tp2, tools / "out3", is_zip=False)
    check((tools / "out3" / "arduino-cli").exists(), "poprawne archiwum rozpakowuje się")


def test_checksum_mismatch():
    import urllib.request
    tools = Path(tempfile.mkdtemp(prefix="sic_tools_"))
    cli = _make_cli(tools)
    cli.CLI_VERSION = "1.0.4"

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    orig_open, orig_retr = urllib.request.urlopen, urllib.request.urlretrieve
    name = {"linux": "arduino-cli_1.0.4_Linux_64bit.tar.gz"}.get(
        "linux" if not sys.platform.startswith(("win", "darwin")) else "")
    if name is None:
        print("  skip: test sumy kontrolnej tylko na Linuksie")
        return
    good = "a" * 64
    urllib.request.urlopen = lambda url, timeout=0: Resp(f"{good}  {name}\n".encode())

    def fake_retrieve(url, dest):
        Path(dest).write_bytes(b"to nie jest arduino-cli")
    cli._download = lambda url, dest: fake_retrieve(url, dest)   # FIX42: pobieranie przez _download
    try:
        try:
            cli.ensure_cli()
            check(False, "błędna suma powinna przerwać instalację")
        except RuntimeError as e:
            check("SHA-256" in str(e), "błędna suma SHA-256 odrzucona")
        check(not (tools / name).exists(), "podejrzane archiwum usunięte")
        check(not cli.cli_path.exists(), "nic nie zostało zainstalowane")
        # brak wpisu w checksums → odmowa
        cli.PINNED_SHA256 = {}   # FIX44: bez wpisu w kodzie program sięga po checksums z wydania
        urllib.request.urlopen = lambda url, timeout=0: Resp(b"deadbeef  inny_plik.zip\n")
        try:
            cli.ensure_cli()
            check(False, "brak sumy powinien przerwać instalację")
        except RuntimeError as e:
            check("sumy" in str(e).lower(), "brak sumy kontrolnej = odmowa")
    finally:
        urllib.request.urlopen, urllib.request.urlretrieve = orig_open, orig_retr


def test_logging():
    from logging.handlers import RotatingFileHandler
    import core.config  # noqa: F401
    root = logging.getLogger()
    rot = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
    check(len(rot) == 1, "dokładnie jeden rotowany handler pliku")
    check(rot[0].maxBytes == 2 * 1024 * 1024 and rot[0].backupCount == 3, "limit 2 MB x 3 kopie")
    check(root.level == logging.INFO, "domyślny poziom INFO")
    import core.logger  # noqa: F401
    check(len([h for h in root.handlers if isinstance(h, RotatingFileHandler)]) == 1, "ponowny import nie dubluje handlerów")


def test_no_bare_except():
    bad = []
    for p in ROOT.rglob("*.py"):
        if "tests" in p.parts or p.name == "run_all.py":
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.match(r"^\s*except:\s*$", line):
                bad.append(f"{p.relative_to(ROOT)}:{i}")
    check(not bad, f"brak gołych except: ({bad[:3]})")


if __name__ == "__main__":
    for fn in [test_secrets, test_settings_manager_never_writes_key, test_archive_safety,
               test_checksum_mismatch, test_logging, test_no_bare_except]:
        print(fn.__name__)
        fn()
    print("\nFIX37 OK")
