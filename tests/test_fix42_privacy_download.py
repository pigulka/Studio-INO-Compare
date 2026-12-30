#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX42:
1) historia czatu: ONLINE domyślnie nie trafia na dysk, wyłączenie kasuje plik, wygasanie po N dniach, prawa 0600,
2) pobieranie arduino-cli: limit czasu, urwane połączenie, limit rozmiaru,
3) zgoda na wysyłanie do OpenAI: pytanie tylko raz, odmowa nic nie zapamiętuje.
"""
import http.server
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
HOME = tempfile.mkdtemp(prefix="fix42_home_")
os.environ["HOME"] = HOME
os.environ["USERPROFILE"] = HOME


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


from core.ai.chat_memory import ChatMemory  # noqa: E402
from core.ai.privacy import ensure_online_consent, history_enabled  # noqa: E402
from core.config import SettingsManager  # noqa: E402

MSG = [{"role": "user", "content": "SSID=domowa_siec haslo=tajne"}]

print("[1] historia czatu")
D = SettingsManager.DEFAULT
check(D.get("ai_chat_save_online") is False and D.get("ai_chat_save_local") is True
      and D.get("ai_online_consent") is False and D.get("ai_chat_retention_days") == 30,
      "domyślne ustawienia prywatności w SettingsManager.DEFAULT")
mem = ChatMemory({})
check(not history_enabled({}, "ONLINE") and history_enabled({}, "LOCAL"), "domyślnie: ONLINE bez zapisu, LOCAL z zapisem")
mem.save("ONLINE", MSG)
check(not mem._file_path("ONLINE").exists(), "ONLINE: plik historii nie powstaje")
mem.save("LOCAL", MSG)
p_local = mem._file_path("LOCAL")
check(p_local.exists() and len(mem.load("LOCAL")) == 1, "LOCAL: zapis i odczyt działają")
if os.name == "posix":
    check((p_local.stat().st_mode & 0o777) == 0o600, "plik historii ma prawa 0600")

on = ChatMemory({"ai_chat_save_online": True})
on.save("ONLINE", MSG)
check(on._file_path("ONLINE").exists() and len(on.load("ONLINE")) == 1, "po włączeniu ONLINE jest zapisywane")
off = ChatMemory({"ai_chat_save_online": False})
check(off.load("ONLINE") == [] and not off._file_path("ONLINE").exists(),
      "po wyłączeniu stary plik ONLINE jest kasowany przy odczycie")
on.save("ONLINE", MSG)
off.save("ONLINE", MSG)
check(not off._file_path("ONLINE").exists(), "po wyłączeniu zapis kasuje istniejący plik")

old = time.time() - 40 * 86400
os.utime(p_local, (old, old))
check(ChatMemory({"ai_chat_retention_days": 30}).load("LOCAL") == [] and not p_local.exists(),
      "historia starsza niż 30 dni jest usuwana")
mem.save("LOCAL", MSG)
os.utime(p_local, (old, old))
check(len(ChatMemory({"ai_chat_retention_days": 0}).load("LOCAL")) == 1, "retention=0 oznacza brak wygasania")

print("[3] zgoda na wysyłanie do OpenAI")
st = {}
asked = []
check(ensure_online_consent(st, ask=lambda t: asked.append(t) or False) is False and not st.get("ai_online_consent"),
      "odmowa: false i nic nie zapamiętane")
check(ensure_online_consent(st, ask=lambda t: asked.append(t) or True) is True and st.get("ai_online_consent") is True,
      "zgoda: true i zapamiętana")
n = len(asked)
check(ensure_online_consent(st, ask=lambda t: asked.append(t) or False) is True and len(asked) == n,
      "po zgodzie nie pytamy ponownie")
check("OpenAI" in asked[0] and "LOCAL" in asked[0], "tekst zgody wspomina OpenAI i tryb LOCAL")
check(ensure_online_consent({}, ask=lambda t: (_ for _ in ()).throw(RuntimeError("x"))) is False,
      "błąd okna zgody traktowany jako odmowa")

print("[3b] zgoda podpięta w panelach przed wysyłką")
src = (ROOT / "ui/panels/ai_build_assistant.py").read_text(encoding="utf-8")
i_c, i_t = src.index("ensure_online_consent(self.settings)"), src.index("threading.Thread(target=self._worker_send")
check(i_c < i_t, "AI Chat pyta o zgodę przed startem wątku wysyłki")
src = (ROOT / "ui/panels/openai_panel.py").read_text(encoding="utf-8")
i_c, i_t = src.index("ensure_online_consent(self.settings)"), src.index("thread = threading.Thread(")
check(i_c < i_t, "panel AI Online pyta o zgodę przed startem wątku wysyłki")

print("[2] pobieranie arduino-cli")
from cli.arduino_cli import ArduinoCLIManager  # noqa: E402

BODY = b"x" * 300_000


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        try:
            if self.path == "/ok":
                self.send_response(200); self.send_header("Content-Length", str(len(BODY))); self.end_headers()
                self.wfile.write(BODY)
            elif self.path == "/short":
                self.send_response(200); self.send_header("Content-Length", str(len(BODY))); self.end_headers()
                self.wfile.write(BODY[:1000])
            elif self.path == "/stall":
                self.send_response(200); self.send_header("Content-Length", str(len(BODY))); self.end_headers()
                self.wfile.write(BODY[:1000]); self.wfile.flush(); time.sleep(3)
            elif self.path == "/big":
                self.send_response(200); self.send_header("Content-Length", str(len(BODY))); self.end_headers()
                self.wfile.write(BODY)
        except (BrokenPipeError, ConnectionResetError):
            pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
cli = ArduinoCLIManager.__new__(ArduinoCLIManager)
dest = Path(HOME) / "dl.bin"
cli._download(base + "/ok", dest)
check(dest.read_bytes() == BODY, "kompletny plik pobrany bez zmian")
for path, what in (("/short", "urwane połączenie"), ("/stall", "brak danych")):
    cli.DOWNLOAD_TIMEOUT_S = 1
    t0 = time.time()
    try:
        cli._download(base + path, dest)
        check(False, f"{what} powinno dać błąd")
    except Exception:
        check(time.time() - t0 < 2.8, f"{what}: błąd bez wiszenia")
cli.DOWNLOAD_TIMEOUT_S = 30
cli.DOWNLOAD_MAX_BYTES = 100_000
try:
    cli._download(base + "/big", dest)
    check(False, "przekroczenie limitu rozmiaru powinno dać błąd")
except RuntimeError as e:
    check("limit" in str(e), "limit rozmiaru odrzuca zbyt duży plik")
srv.shutdown()
print("RESULT: FIX42 = PASS")
