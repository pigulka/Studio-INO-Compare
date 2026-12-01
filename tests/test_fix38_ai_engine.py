#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FIX38 – jeden silnik AI:
- Ollama /api/chat z historią + fallback /api/generate,
- parametry OpenAI zależne od rodziny modelu (gpt-5: max_completion_tokens, bez temperature),
- załączniki (pełny prompt) trafiają do ONLINE – wcześniej wysyłana była tylko historia,
- czytelne komunikaty błędów (401/429/5xx/brak połączenia/timeout),
- resolve_local: stare i nowe klucze, tryb z adresu,
- panel „AI lokalne” używa tego samego silnika i modelu co AI Chat.
Uruchamiać pod X (xvfb-run) albo normalnie na Windows.
"""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.ai import engine  # noqa: E402
from core.ai.ai_router import AIRouter  # noqa: E402

SEEN = []          # (path, payload, headers)
MODE = {"chat404": False, "status": 200, "sleep": 0}


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, status=200):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0") or 0)
        data = json.loads(self.rfile.read(n) or b"{}")
        SEEN.append((self.path, data, dict(self.headers)))
        if MODE["sleep"]:
            time.sleep(MODE["sleep"])
        if MODE["status"] != 200:
            return self._send({"error": {"message": "szczegóły błędu"}}, MODE["status"])
        if self.path == "/api/chat":
            if MODE["chat404"]:
                return self._send({"error": "404 page not found"}, 404)
            return self._send({"message": {"role": "assistant", "content": "OLLAMA CHAT OK"},
                               "prompt_eval_count": 3, "eval_count": 4})
        if self.path == "/api/generate":
            return self._send({"response": "OLLAMA GENERATE OK"})
        if self.path in ("/v1/chat/completions", "/api/chat/completions"):
            return self._send({"choices": [{"message": {"content": "COMPAT OK"}}],
                               "usage": {"prompt_tokens": 5, "completion_tokens": 6, "total_tokens": 11}})
        return self._send({"error": "not found"}, 404)


class FakeSettings:
    def __init__(self, **kw):
        self.d = dict(kw)

    def get(self, k, default=None):
        return self.d.get(k, default)

    def set(self, k, v):
        self.d[k] = v

    def save(self, *a, **k):
        pass


def test_resolve():
    c = engine.resolve_local({"ollama_url": "http://h:11434/api/generate", "ollama_model": "m1"})
    check((c.mode, c.url, c.model) == ("ollama", "http://h:11434", "m1"), "stare klucze ollama_* → tryb ollama, baza URL")
    c = engine.resolve_local({"local_ai_url": "http://h:3000", "local_ai_model": "x"})
    check(c.mode == "openwebui" and c.url == "http://h:3000/api/chat/completions", "sam host → endpoint Open WebUI")
    c = engine.resolve_local({"local_ai_url": "http://h:1234/v1/chat/completions", "ollama_model": "m2"})
    check(c.mode == "openwebui" and c.model == "m2", "model z ollama_model, gdy brak local_ai_model")
    check(engine.ollama_base("http://h:11434/api/chat/") == "http://h:11434", "ollama_base obcina /api/chat")
    s = FakeSettings(local_ai_model="a", ollama_model="b")
    engine.set_local_model(s, "nowy")
    check(s.d["local_ai_model"] == "nowy" and s.d["ollama_model"] == "b", "set_local_model pisze pod klucz czytany przez resolve_local")
    s = FakeSettings(ollama_model="b")
    engine.set_local_model(s, "nowy")
    check(s.d["ollama_model"] == "nowy" and "local_ai_model" not in s.d, "bez local_ai_model zapis do ollama_model")


def test_invalid_model_fix(host):
    """FIX41: ustawienia z prawdziwego komputera miały 'gpt-4-mini' (taki model nie istnieje → 404)."""
    import json, os, tempfile
    from pathlib import Path
    home = tempfile.mkdtemp()
    (Path(home) / ".arduino_editor").mkdir()
    (Path(home) / ".arduino_editor" / "settings.json").write_text(
        json.dumps({"openai_model": "gpt-4-mini", "openai_default_model_revision": 2}), encoding="utf-8")
    old = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE")}
    os.environ["HOME"] = os.environ["USERPROFILE"] = home
    try:
        import importlib
        import core.config as cfg
        importlib.reload(cfg)
        sm = cfg.SettingsManager()
        check(sm.get("openai_model") == "gpt-4o-mini", "gpt-4-mini poprawione na gpt-4o-mini")
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    MODE["status"] = 404
    try:
        r = engine.OpenAIBackend("k", "gpt-4-mini", url=host + "/v1/chat/completions").ask("x")
    finally:
        MODE["status"] = 200
    check("gpt-4-mini" in r.error and "AI Online" in r.error, "404 wskazuje nazwę modelu i co zrobić")


def test_build_messages():
    hist = [{"role": "user", "content": "pierwsze"}, {"role": "assistant", "content": "odp"},
            {"role": "user", "content": "krótkie pytanie"}]
    m = engine.build_messages("krótkie pytanie\n===== FILE =====\nkod", hist)
    check(m[0]["role"] == "system", "dodany komunikat systemowy")
    check(len(m) == 4 and m[-1]["content"].endswith("kod"), "ostatnia wiadomość podmieniona na pełny prompt")
    check(hist[-1]["content"] == "krótkie pytanie", "historia nie jest modyfikowana")


def test_backends(host):
    SEEN.clear(); MODE.update(chat404=False, status=200, sleep=0)
    hist = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]
    r = AIRouter({"ollama_url": host + "/api/generate", "ollama_model": "llama3.2"}).send("PEŁNY C + log", "LOCAL", hist)
    check(r.ok and r.text == "OLLAMA CHAT OK", "LOCAL/Ollama przez /api/chat")
    path, payload, _ = SEEN[-1]
    check(path == "/api/chat" and len(payload["messages"]) == 4, "historia rozmowy wysłana do LOCAL")
    check(payload["messages"][-1]["content"] == "PEŁNY C + log", "LOCAL dostaje pełny prompt z załącznikami")
    check(r.usage and r.usage["total_tokens"] == 7, "zużycie tokenów z Ollama")
    # fallback na stare Ollamy
    SEEN.clear(); MODE["chat404"] = True
    r = AIRouter({"ollama_url": host, "local_ai_mode": "ollama"}).send("x", "LOCAL")
    check(r.ok and r.text == "OLLAMA GENERATE OK" and [p for p, *_ in SEEN] == ["/api/chat", "/api/generate"],
          "fallback /api/generate, gdy brak /api/chat")
    MODE["chat404"] = False
    # Open WebUI / compat + klucz
    SEEN.clear()
    r = AIRouter({"local_ai_url": host + "/v1/chat/completions", "local_ai_model": "q", "local_ai_api_key": "sk-loc"}).send("x", "LOCAL")
    check(r.ok and r.text == "COMPAT OK", "LOCAL/OpenAI-compatible")
    check(SEEN[-1][2].get("Authorization") == "Bearer sk-loc", "klucz lokalny w nagłówku")
    # OpenAI – parametry zależne od modelu
    SEEN.clear()
    b5 = engine.OpenAIBackend("k", "gpt-5.4-mini", url=host + "/v1/chat/completions")
    r = b5.ask("x")
    p5 = SEEN[-1][1]
    check(r.ok and "max_completion_tokens" in p5 and "temperature" not in p5 and "max_tokens" not in p5,
          "gpt-5: max_completion_tokens, bez temperature")
    SEEN.clear()
    engine.OpenAIBackend("k", "gpt-4o", url=host + "/v1/chat/completions").ask("x")
    p4 = SEEN[-1][1]
    check("max_tokens" in p4 and "temperature" in p4 and "max_completion_tokens" not in p4, "gpt-4o: max_tokens + temperature")
    check(engine.OpenAIBackend("", "gpt-5").ask("x").error.startswith("Brak klucza"), "brak klucza OpenAI → czytelny błąd")
    # ONLINE: załączniki trafiają do OpenAI (wcześniej tylko historia)
    SEEN.clear()
    orig = engine.OPENAI_URL
    engine.OpenAIBackend.__init__.__defaults__ = (engine.DEFAULT_TIMEOUT_S, host + "/v1/chat/completions")
    try:
        r = AIRouter({"openai_api_key": "k", "openai_model": "gpt-4o"}).send(
            "pytanie\n===== LOG =====\nerror: x", "ONLINE", [{"role": "user", "content": "pytanie"}])
    finally:
        engine.OpenAIBackend.__init__.__defaults__ = (engine.DEFAULT_TIMEOUT_S, orig)
    check(r.ok and "===== LOG =====" in SEEN[-1][1]["messages"][-1]["content"], "ONLINE dostaje log/plik/zaznaczenie")


def test_errors(host):
    MODE.update(chat404=False, sleep=0)
    for code, needle in [(401, "klucz"), (429, "limit"), (500, "niedostępny"), (404, "404")]:
        MODE["status"] = code
        r = engine.OpenAIBackend("k", "gpt-4o", url=host + "/v1/chat/completions").ask("x")
        check((not r.ok) and needle in r.error.lower() and "szczegóły błędu" in r.error, f"HTTP {code} → czytelny komunikat")
    MODE["status"] = 200
    r = AIRouter({"ollama_url": "http://127.0.0.1:9", "ollama_model": "m"}).send("x", "LOCAL")
    check((not r.ok) and "ollama serve" in r.error, "brak połączenia z LOCAL → podpowiedź")
    MODE["sleep"] = 1.5
    t = engine.OpenAICompatBackend(host + "/v1/chat/completions", "m", timeout=0.3).ask("x")
    MODE["sleep"] = 0
    check((not t.ok) and "czas" in t.error.lower(), "timeout → komunikat o przekroczeniu czasu")
    check(not AIRouter({}).send("x", "INVALID").ok, "nieznany provider odrzucony")


def test_local_panel(host):
    import tkinter as tk
    from ui.theme import Theme
    from ui.panels.local_ai_panel import LocalAIPanel
    MODE.update(chat404=False, status=200, sleep=0)
    root = tk.Tk()
    try:
        s = FakeSettings(ollama_url=host + "/api/generate", ollama_model="z-ustawien")
        panel = LocalAIPanel(root, Theme.THEMES["graphite"], settings=s)
        check(panel.model_var.get() == "z-ustawien" and panel.url_var.get() == host + "/api/generate",
              "panel startuje z tych samych ustawień co AI Chat")
        panel.model_var.set("wybrany"); SEEN.clear()
        panel._worker_run(panel.url_var.get(), "wybrany", "pytanie")
        out = []
        while not panel._q.empty():
            out.append(panel._q.get())
        check(any("OLLAMA CHAT OK" in str(v) for k, v in out if k == "text"), "odpowiedź pokazana w panelu")
        check(SEEN[-1][1]["model"] == "wybrany", "wysłany model z pola panelu")
        check(s.d["ollama_model"] == "wybrany", "wybór modelu zapisany dla AI Chat")
        SEEN.clear(); MODE["status"] = 429
        panel._worker_run(panel.url_var.get(), "wybrany", "x")
        out = []
        while not panel._q.empty():
            out.append(panel._q.get())
        check(any("limit" in str(v).lower() for k, v in out if k == "text"), "błąd z silnika widoczny w panelu")
    finally:
        MODE["status"] = 200
        root.destroy()


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        for fn, args in [(test_resolve, ()), (test_build_messages, ()), (test_backends, (host,)),
                         (test_errors, (host,)), (test_invalid_model_fix, (host,)), (test_local_panel, (host,))]:
            print(fn.__name__)
            fn(*args)
        print("\nFIX38 OK")
    finally:
        srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    main()
