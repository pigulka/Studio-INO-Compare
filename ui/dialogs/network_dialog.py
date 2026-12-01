#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Okno testu sieci (FIX33).

Wcześniej moduł zawierał dwie klasy, z których żadna nie działała
(brak importu Theme, nieistniejąca klasa NetTools, kopia BOARD_DATABASE
z błędnymi duplikatami kluczy). Teraz: jedna klasa, testy wykonywane
w wątku (GUI nie zamiera na czas pingu), wyniki przekazywane kolejką.
"""
from __future__ import annotations

import platform
import queue
import socket
import subprocess
import threading
import tkinter as tk
import urllib.request
from tkinter.scrolledtext import ScrolledText
from typing import Tuple

from ui.theme import Theme


class NetTools:
    """Proste, niezależne od GUI testy sieci. Każdy zwraca (ok, komunikat)."""

    @staticmethod
    def ping(host: str, timeout_s: float = 2.0) -> Tuple[bool, str]:
        host = (host or "").strip()
        if not host:
            return False, "[PING] brak hosta"
        if platform.system().lower().startswith("win"):
            cmd = ["ping", "-n", "1", "-w", str(int(timeout_s * 1000)), host]
        else:
            cmd = ["ping", "-c", "1", "-W", str(max(1, int(timeout_s))), host]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s + 3)  # noqa: S603
        except FileNotFoundError:
            return False, "[PING] brak polecenia ping w systemie"
        except subprocess.TimeoutExpired:
            return False, f"[PING] {host}: przekroczony czas"
        out = ((p.stdout or "") + (p.stderr or "")).strip()
        ok = p.returncode == 0
        return ok, f"[PING] {host}: {'✅ OK' if ok else '❌ brak odpowiedzi'}\n{out}"

    @staticmethod
    def resolve_dns(host: str) -> Tuple[bool, str]:
        try:
            ip = socket.gethostbyname(host)
            return True, f"[DNS] {host} → {ip} ✅"
        except OSError as e:
            return False, f"[DNS] {host}: ❌ {e}"

    @staticmethod
    def tcp_connect(host: str, port: int, timeout_s: float = 5.0) -> Tuple[bool, str]:
        try:
            with socket.create_connection((host, port), timeout=timeout_s):
                return True, f"[TCP] {host}:{port} ✅ połączono"
        except OSError as e:
            return False, f"[TCP] {host}:{port} ❌ {e}"

    @staticmethod
    def https_head(url: str, timeout_s: float = 6.0) -> Tuple[bool, str]:
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=timeout_s) as r:  # noqa: S310 (stały URL https)
                return True, f"[HTTPS] {url} ✅ HTTP {getattr(r, 'status', '?')}"
        except Exception as e:  # noqa: BLE001
            return False, f"[HTTPS] {url} ❌ {e}"


class NetworkTestDialog(tk.Toplevel):
    """Ping bramy + test dostępu do serwerów Arduino; ustawienie trybu offline."""

    ARDUINO_HOST = "downloads.arduino.cc"

    def __init__(self, master: tk.Tk):
        super().__init__(master)
        self.title("Test sieci (online/offline)")
        self.geometry("620x420")
        self.minsize(520, 360)

        theme = getattr(master, "theme", None) or Theme.get("deep_black")
        bg = theme.get("bg", "#1e1e1e")
        bg2 = theme.get("bg2", "#252526")
        fg = theme.get("fg", "#d4d4d4")
        accent = theme.get("accent", "#007acc")
        self.configure(bg=bg)

        self._q: "queue.Queue[str]" = queue.Queue()
        self._busy = False

        self.host_var = tk.StringVar(value="192.168.1.1")

        top = tk.Frame(self, bg=bg)
        top.pack(fill="x", padx=10, pady=10)
        tk.Label(top, text="Brama / host:", bg=bg, fg=fg).pack(side="left")
        tk.Entry(top, textvariable=self.host_var, width=18, bg=bg2, fg=fg,
                 insertbackground=fg, relief="flat").pack(side="left", padx=8)
        self.btn_ping = tk.Button(top, text="Ping", command=self._do_ping, bg=bg2, fg=fg, relief="flat")
        self.btn_ping.pack(side="left", padx=4)
        self.btn_full = tk.Button(top, text="Pełny test ONLINE", command=self._do_full,
                                  bg=accent, fg="white", relief="flat")
        self.btn_full.pack(side="left", padx=4)
        tk.Button(top, text="Zamknij", command=self.destroy, bg=bg2, fg=fg, relief="flat").pack(side="right", padx=4)

        self.out = ScrolledText(self, height=12, wrap="word", bg=bg2, fg=fg, relief="flat")
        self.out.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        bottom = tk.Frame(self, bg=bg)
        bottom.pack(fill="x", padx=10, pady=(0, 10))
        tk.Button(bottom, text="Ustaw OFFLINE MODE", command=lambda: self._set_offline(True),
                  bg=bg2, fg=fg, relief="flat").pack(side="left", padx=4)
        tk.Button(bottom, text="Ustaw ONLINE MODE", command=lambda: self._set_offline(False),
                  bg=bg2, fg=fg, relief="flat").pack(side="left", padx=4)

        self._log("Gotowe. Użyj „Ping” albo „Pełny test ONLINE”.")
        self.after(100, self._poll)

    # --------------------------------------------------------------
    def _log(self, s: str) -> None:
        try:
            self.out.insert("end", s + "\n")
            self.out.see("end")
        except tk.TclError:
            pass

    def _poll(self) -> None:
        try:
            while True:
                msg = self._q.get_nowait()
                if msg == "\x00done":
                    self._set_busy(False)
                else:
                    self._log(msg)
        except queue.Empty:
            pass
        try:
            self.after(100, self._poll)
        except tk.TclError:
            pass

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_ping, self.btn_full):
            try:
                b.configure(state=state)
            except tk.TclError:
                pass

    def _run_bg(self, fn) -> None:
        if self._busy:
            return
        self._set_busy(True)

        def worker():
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                self._q.put(f"❌ Błąd testu: {e}")
            finally:
                self._q.put("\x00done")

        threading.Thread(target=worker, daemon=True).start()

    def _do_ping(self) -> None:
        host = self.host_var.get()
        self._run_bg(lambda: self._q.put(NetTools.ping(host)[1]))

    def _do_full(self) -> None:
        host = self.host_var.get()

        def job():
            self._q.put("=== TEST SIECI ===")
            results = [
                NetTools.ping(host),
                NetTools.resolve_dns(self.ARDUINO_HOST),
                NetTools.tcp_connect(self.ARDUINO_HOST, 443),
                NetTools.https_head(f"https://{self.ARDUINO_HOST}/"),
            ]
            for _, msg in results:
                self._q.put(msg)
            online = all(ok for ok, _ in results[1:])  # brama nie musi odpowiadać na ping
            self._q.put("\nWYNIK: " + ("ONLINE ✅" if online else
                                        "OFFLINE / BLOKADA ⚠️ – rozważ tryb offline"))

        self._run_bg(job)

    def _set_offline(self, offline: bool) -> None:
        try:
            settings = getattr(self.master, "settings", None)
            if settings is not None:
                settings.set("offline_mode", bool(offline))
                settings.save()
                self._log(f"✅ Ustawiono offline_mode = {bool(offline)}.")
        except Exception as e:  # noqa: BLE001
            self._log(f"❌ Nie udało się zapisać ustawień: {e}")
