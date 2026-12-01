# -*- coding: utf-8 -*-
"""
Jeden silnik AI dla całej aplikacji (FIX38).

Wcześniej istniały cztery niezależne implementacje HTTP (router LOCAL,
OpenAIClient, panel „AI Online”, panel „AI lokalne”) z różnymi limitami czasu,
różnymi parametrami modeli i różnymi komunikatami błędów. Teraz wszystko
przechodzi przez `make_backend()` / `Backend.chat()`.

Backendy:
  - OpenAIBackend       – api.openai.com (parametry zależne od rodziny modelu)
  - OpenAICompatBackend – Open WebUI, LM Studio, vLLM… (/chat/completions)
  - OllamaBackend       – /api/chat (z historią), fallback /api/generate (stare Ollamy)

Ustawienia (settings.json) czytane w jednym miejscu: `resolve_local()`.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from core.ai.http_json import post_json

log = logging.getLogger("ArduinoEditor")

DEFAULT_SYSTEM = ("Jesteś pomocnym asystentem programowania Arduino i Python. "
                  "Odpowiadaj po polsku, konkretnie i zwięźle.")
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
OLLAMA_DEFAULT = "http://127.0.0.1:11434"
DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"
DEFAULT_TIMEOUT_S = 120
MAX_ERR_CHARS = 300


@dataclass
class AIResult:
    ok: bool
    text: str = ""
    error: str = ""
    provider: str = ""
    model: str = ""
    usage: Optional[Dict[str, Optional[int]]] = None


# ---------------------------------------------------------------------------
# Błędy
# ---------------------------------------------------------------------------

def _error_detail(body_text: str, data: Any) -> str:
    """Wyciąga czytelny opis z odpowiedzi błędu (OpenAI / Ollama / Open WebUI)."""
    msg = ""
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            msg = str(err.get("message") or "")
        elif isinstance(err, str):
            msg = err
        if not msg:
            msg = str(data.get("detail") or data.get("message") or "")
    if not msg:
        msg = (body_text or "").strip()
    msg = re.sub(r"\s+", " ", msg)
    return msg[:MAX_ERR_CHARS]


def friendly_http_error(status: int, detail: str, provider: str, model: str = "") -> str:
    where = "OpenAI" if provider == "ONLINE" else "lokalnym AI"
    hints = {
        400: "Zapytanie odrzucone (400) – sprawdź nazwę modelu i długość kontekstu.",
        401: f"Nieprawidłowy lub brakujący klucz API (401) w {where}.",
        403: f"Brak dostępu (403) do modelu lub usługi w {where}.",
        404: (f"Nie znaleziono endpointu albo modelu '{model}' (404)."
              if provider == "LOCAL" else
              f"Model '{model}' nie istnieje lub nie masz do niego dostępu (404). "
              "Wybierz model z listy w zakładce AI Online."),
        408: "Serwer AI nie odpowiedział na czas (408).",
        429: "Przekroczony limit zapytań lub brak środków na koncie (429).",
    }
    if status in hints:
        base = hints[status]
    elif status >= 500:
        base = f"Serwer AI jest niedostępny lub przeciążony ({status})."
    else:
        base = f"Błąd HTTP {status}."
    return f"{base} {detail}".strip() if detail else base


def friendly_conn_error(exc: Exception, provider: str, url: str, timeout: float) -> str:
    text = str(exc)
    if "timeout" in text.lower() or "timed out" in text.lower():
        return f"Przekroczono czas oczekiwania ({int(timeout)} s) na odpowiedź AI."
    host = urlparse(url).netloc or url
    if provider == "LOCAL":
        return (f"Nie można połączyć się z lokalnym AI ({host}): {text}. "
                "Sprawdź, czy 'ollama serve' / Open WebUI działa i czy adres jest poprawny.")
    return f"Nie można połączyć się z OpenAI ({host}): {text}. Sprawdź połączenie z internetem i proxy."


# ---------------------------------------------------------------------------
# Wiadomości
# ---------------------------------------------------------------------------

def build_messages(prompt: str, history: Optional[List[Dict[str, str]]] = None,
                   system: str = DEFAULT_SYSTEM) -> List[Dict[str, str]]:
    """Składa listę wiadomości do wysłania.

    `prompt` to PEŁNA treść ostatniej wiadomości użytkownika (z dołączonym logiem,
    zaznaczeniem, plikiem). W historii przechowywana jest krótka wersja – tutaj
    podmieniamy ostatnią wiadomość użytkownika na pełną, tylko na czas wysyłki.
    """
    msgs: List[Dict[str, str]] = []
    for m in (history or []):
        if isinstance(m, dict) and m.get("role") in ("system", "user", "assistant") and m.get("content"):
            msgs.append({"role": m["role"], "content": str(m["content"])})
    if msgs and msgs[-1]["role"] == "user":
        msgs[-1] = {"role": "user", "content": prompt}
    else:
        msgs.append({"role": "user", "content": prompt})
    if not any(m["role"] == "system" for m in msgs):
        msgs.insert(0, {"role": "system", "content": system})
    return msgs


# ---------------------------------------------------------------------------
# Backendy
# ---------------------------------------------------------------------------

def _uses_completion_tokens(model: str) -> bool:
    """Rodzina GPT-5 / o-series: max_completion_tokens i brak temperature."""
    m = (model or "").lower()
    return m.startswith(("gpt-5", "o1", "o3", "o4"))


class Backend:
    provider = ""

    def __init__(self, model: str, timeout: float = DEFAULT_TIMEOUT_S):
        self.model = model
        self.timeout = timeout

    def chat(self, messages: List[Dict[str, str]]) -> AIResult:  # pragma: no cover - interfejs
        raise NotImplementedError

    def ask(self, prompt: str, history=None, system: str = DEFAULT_SYSTEM) -> AIResult:
        return self.chat(build_messages(prompt, history, system))

    # wspólne: POST + obsługa błędów
    def _post(self, url: str, payload: dict, headers: dict):
        """Zwraca (response, None) albo (None, AIResult z błędem)."""
        try:
            r = post_json(url, payload, headers=headers, timeout=self.timeout)
        except Exception as e:
            log.info("AI %s: błąd połączenia: %s", self.provider, e)
            return None, AIResult(False, "", friendly_conn_error(e, self.provider, url, self.timeout),
                                  self.provider, self.model)
        return r, None

    def _http_fail(self, r) -> AIResult:
        detail = _error_detail(getattr(r, "text", ""), getattr(r, "data", None))
        log.info("AI %s: HTTP %s %s", self.provider, r.status_code, detail)
        return AIResult(False, "", friendly_http_error(r.status_code, detail, self.provider, self.model),
                        self.provider, self.model)


class OpenAICompatBackend(Backend):
    """/chat/completions w stylu OpenAI (Open WebUI, LM Studio, vLLM…)."""
    provider = "LOCAL"

    def __init__(self, url: str, model: str, api_key: str = "", timeout: float = DEFAULT_TIMEOUT_S):
        super().__init__(model, timeout)
        self.url = url
        self.api_key = (api_key or "").strip()

    def _payload(self, messages):
        return {"model": self.model, "messages": messages, "temperature": 0.2, "stream": False}

    def chat(self, messages):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        r, err = self._post(self.url, self._payload(messages), headers)
        if err:
            return err
        if r.status_code != 200:
            return self._http_fail(r)
        try:
            data = r.json()
            txt = (data["choices"][0]["message"]["content"] or "").strip()
        except Exception:
            data, txt = {}, ""
        if not txt:
            return AIResult(False, "", "AI nie zwróciło odpowiedzi (pusty content). "
                                       "Sprawdź adres, model i klucz API.", self.provider, self.model)
        u = data.get("usage") if isinstance(data, dict) else None
        usage = None
        if isinstance(u, dict):
            usage = {"input_tokens": u.get("prompt_tokens"), "output_tokens": u.get("completion_tokens"),
                     "total_tokens": u.get("total_tokens")}
        return AIResult(True, txt, "", self.provider, self.model, usage)


class OpenAIBackend(OpenAICompatBackend):
    provider = "ONLINE"

    def __init__(self, api_key: str, model: str = DEFAULT_OPENAI_MODEL,
                 timeout: float = DEFAULT_TIMEOUT_S, url: str = OPENAI_URL):
        super().__init__(url, (model or DEFAULT_OPENAI_MODEL).strip(), api_key, timeout)

    def _payload(self, messages):
        p = {"model": self.model, "messages": messages}
        if _uses_completion_tokens(self.model):
            p["max_completion_tokens"] = 4000   # rozumowanie też zużywa limit
        else:
            p["max_tokens"] = 2000
            p["temperature"] = 0.7
        return p

    def chat(self, messages):
        if not self.api_key:
            return AIResult(False, "", "Brak klucza OpenAI – wpisz go w zakładce AI Online "
                                       "albo ustaw zmienną OPENAI_API_KEY", self.provider, self.model)
        return super().chat(messages)


class OllamaBackend(Backend):
    provider = "LOCAL"

    def __init__(self, base_url: str, model: str, api_key: str = "", timeout: float = DEFAULT_TIMEOUT_S):
        super().__init__(model, timeout)
        self.base = base_url.rstrip("/")
        self.api_key = (api_key or "").strip()

    def chat(self, messages):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        r, err = self._post(self.base + "/api/chat",
                            {"model": self.model, "messages": messages, "stream": False}, headers)
        if err:
            return err
        if r.status_code == 404 and "model" not in (getattr(r, "text", "") or "").lower():
            return self._generate_fallback(messages, headers)   # bardzo stara Ollama bez /api/chat
        if r.status_code != 200:
            return self._http_fail(r)
        try:
            data = r.json()
            txt = ((data.get("message") or {}).get("content") or "").strip()
        except Exception:
            data, txt = {}, ""
        if not txt:
            return AIResult(False, "", "Pusta odpowiedź z Ollama.", self.provider, self.model)
        return AIResult(True, txt, "", self.provider, self.model, self._usage(data))

    def _generate_fallback(self, messages, headers):
        prompt = "\n\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)
        r, err = self._post(self.base + "/api/generate",
                            {"model": self.model, "prompt": prompt, "stream": False}, headers)
        if err:
            return err
        if r.status_code != 200:
            return self._http_fail(r)
        try:
            data = r.json()
            txt = (data.get("response") or "").strip()
        except Exception:
            data, txt = {}, ""
        if not txt:
            return AIResult(False, "", "Pusta odpowiedź z Ollama.", self.provider, self.model)
        return AIResult(True, txt, "", self.provider, self.model, self._usage(data))

    @staticmethod
    def _usage(data):
        if not isinstance(data, dict):
            return None
        a, b = data.get("prompt_eval_count"), data.get("eval_count")
        if a is None and b is None:
            return None
        return {"input_tokens": a, "output_tokens": b, "total_tokens": (a or 0) + (b or 0)}


# ---------------------------------------------------------------------------
# Ustawienia → backend (jedyne miejsce, które zna nazwy kluczy)
# ---------------------------------------------------------------------------

@dataclass
class LocalConfig:
    mode: str                 # "ollama" | "openwebui"
    url: str                  # pełny endpoint (openwebui) albo baza (ollama)
    model: str
    api_key: str = ""
    timeout: float = DEFAULT_TIMEOUT_S
    notes: List[str] = field(default_factory=list)


def _get(settings, key, default=None):
    try:
        v = settings.get(key, default)
    except Exception:
        return default
    return default if v is None else v


def ollama_base(url: str) -> str:
    """http://host:11434/api/generate → http://host:11434"""
    u = (url or "").strip().rstrip("/")
    for suffix in ("/api/generate", "/api/chat", "/api/tags"):
        if u.endswith(suffix):
            u = u[: -len(suffix)]
    return u or OLLAMA_DEFAULT


def resolve_local(settings) -> LocalConfig:
    url = str(_get(settings, "local_ai_url", "") or "").strip()
    if not url:
        url = str(_get(settings, "ollama_url", "") or "").strip() or (OLLAMA_DEFAULT + "/api/generate")
    model = str(_get(settings, "local_ai_model", "") or "").strip() or \
        str(_get(settings, "ollama_model", "") or "").strip() or "llama3.2"
    mode = str(_get(settings, "local_ai_mode", "") or "").strip().lower()
    if mode not in ("ollama", "openwebui"):
        mode = "ollama" if ("11434" in url or url.rstrip("/").endswith(("/api/generate", "/api/chat"))) else "openwebui"
    if mode == "ollama":
        url = ollama_base(url)
    else:
        u = url.rstrip("/")
        if u.count("/") <= 2:                    # tylko host → domyślny endpoint
            u += "/api/chat/completions"
        url = u
    try:
        timeout = float(_get(settings, "ai_timeout_s", DEFAULT_TIMEOUT_S))
    except Exception:
        timeout = DEFAULT_TIMEOUT_S
    return LocalConfig(mode, url, model, str(_get(settings, "local_ai_api_key", "") or ""), timeout)


def get_local_model(settings) -> str:
    return resolve_local(settings).model


def set_local_model(settings, model: str) -> None:
    """Zapis modelu pod kluczem czytanym przez resolve_local()."""
    try:
        key = "local_ai_model" if str(_get(settings, "local_ai_model", "") or "").strip() else "ollama_model"
        if hasattr(settings, "set"):
            settings.set(key, model)
        else:
            settings[key] = model
    except Exception:
        log.debug("set_local_model nieudane", exc_info=True)


def store_local_choice(settings, url: str, model: str) -> None:
    """Zapisuje adres/model wybrane w panelu pod tym samym kluczem, który czyta resolve_local()
    (dzięki temu panel „AI lokalne” i „AI Chat” zawsze używają tego samego modelu)."""
    try:
        use_new = bool(str(_get(settings, "local_ai_url", "") or "").strip())
        settings.set("local_ai_url" if use_new else "ollama_url", url)
        use_new_m = bool(str(_get(settings, "local_ai_model", "") or "").strip())
        settings.set("local_ai_model" if use_new_m else "ollama_model", model)
    except Exception:
        log.debug("store_local_choice nieudane", exc_info=True)


def make_backend(provider: str, settings, overrides: Optional[dict] = None) -> Backend:
    """provider: 'ONLINE' (OpenAI) albo 'LOCAL'. `overrides` nadpisuje pojedyncze ustawienia
    (np. adres/model wpisane w panelu, bez zapisu do settings.json)."""
    prov = (provider or "LOCAL").strip().upper()
    ov = overrides or {}

    class _View:
        def get(self, k, d=None):
            return ov[k] if k in ov else _get(settings, k, d)

    view = _View()
    try:
        timeout = float(view.get("ai_timeout_s", DEFAULT_TIMEOUT_S))
    except Exception:
        timeout = DEFAULT_TIMEOUT_S
    if prov == "ONLINE":
        return OpenAIBackend(str(view.get("openai_api_key", "") or ""),
                             str(view.get("openai_model", DEFAULT_OPENAI_MODEL) or DEFAULT_OPENAI_MODEL),
                             timeout=timeout)
    if prov == "LOCAL":
        cfg = resolve_local(view)
        if cfg.mode == "ollama":
            return OllamaBackend(cfg.url, cfg.model, cfg.api_key, cfg.timeout)
        return OpenAICompatBackend(cfg.url, cfg.model, cfg.api_key, cfg.timeout)
    raise ValueError(f"Nieznany provider: {provider}")
