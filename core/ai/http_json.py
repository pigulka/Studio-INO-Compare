# -*- coding: utf-8 -*-
"""
Lekki klient HTTP/JSON oparty wyłącznie na bibliotece standardowej Pythona.

Cel: AI LOCAL/ONLINE ma działać bez zewnętrznego pakietu `requests`.
FIX26.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib import request, error
from urllib.parse import urlsplit


@dataclass
class JsonHttpResponse:
    status_code: int
    text: str
    data: Any = None

    def json(self) -> Any:
        if self.data is not None:
            return self.data
        if not self.text:
            return {}
        return json.loads(self.text)


def _decode_body(raw: bytes, charset: Optional[str] = None) -> str:
    enc = charset or "utf-8"
    try:
        return raw.decode(enc, errors="replace")
    except Exception:
        return raw.decode("utf-8", errors="replace")


def request_json(
    url: str,
    *,
    method: str = "GET",
    payload: Optional[Any] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 30.0,
) -> JsonHttpResponse:
    scheme = urlsplit(str(url or "")).scheme.lower()
    if scheme not in ("http", "https"):
        # FIX43: urlopen przyjmuje też file:, ftp: itd. – adres z settings.json musi być http(s)
        raise ConnectionError(f"Niedozwolony adres (dozwolone tylko http/https): {str(url)[:80]}")
    req_headers = dict(headers or {})
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json; charset=utf-8")
    req_headers.setdefault("Accept", "application/json")

    req = request.Request(url=url, data=body, headers=req_headers, method=method.upper())
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            charset = None
            try:
                charset = resp.headers.get_content_charset()
            except Exception:
                charset = None
            text = _decode_body(raw, charset)
            try:
                data = json.loads(text) if text else {}
            except Exception:
                data = None
            return JsonHttpResponse(int(getattr(resp, "status", 200) or 200), text, data)
    except error.HTTPError as exc:
        raw = exc.read() if hasattr(exc, "read") else b""
        charset = None
        try:
            charset = exc.headers.get_content_charset() if exc.headers else None
        except Exception:
            charset = None
        text = _decode_body(raw, charset)
        try:
            data = json.loads(text) if text else {}
        except Exception:
            data = None
        return JsonHttpResponse(int(getattr(exc, "code", 0) or 0), text, data)
    except error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise ConnectionError(f"{reason}") from exc
    except TimeoutError as exc:
        raise ConnectionError("timeout") from exc


def get_json(url: str, *, headers: Optional[Dict[str, str]] = None, timeout: float = 30.0) -> JsonHttpResponse:
    return request_json(url, method="GET", headers=headers, timeout=timeout)


def post_json(url: str, payload: Any, *, headers: Optional[Dict[str, str]] = None, timeout: float = 30.0) -> JsonHttpResponse:
    return request_json(url, method="POST", payload=payload, headers=headers, timeout=timeout)
