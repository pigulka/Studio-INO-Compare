#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – ui.dialogs.board_detector."""

import tkinter as tk
from tkinter import messagebox, simpledialog
from typing import Dict, List, Optional, Any
try:
    import serial.tools.list_ports
    import serial
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False
    # symulacja dla environment gdzie brak pyserial
    serial = None

from core.constants import BOARD_DATABASE, ESP32_VARIANTS

from core.logger import logger
from core.config import SettingsManager

class BoardDetector:
    """Detektor płytek Arduino/ESP po VID/PID"""
    
    @staticmethod
    def detect_from_port(port_name: str) -> Optional[Dict[str, Any]]:
        """
        Wykrywa płytkę na podstawie portu COM.
        Zwraca słownik z informacjami o płytce lub None.
        """
        if not HAS_PYSERIAL:
            logger.warning("pyserial niedostępne - nie można wykryć płytki")
            return None
        
        try:
            ports = list(serial.tools.list_ports.comports())
            for port in ports:
                if port.device.upper() == port_name.upper():
                    return BoardDetector._analyze_port(port)
        except Exception as e:
            logger.error(f"Błąd podczas skanowania portów: {e}")
        
        return None
    
    @staticmethod
    def detect_all_ports() -> List[Dict[str, Any]]:
        """
        Wykrywa wszystkie podłączone płytki.
        Zwraca listę słowników z informacjami.
        """
        results = []
        if not HAS_PYSERIAL:
            return results
        
        try:
            ports = list(serial.tools.list_ports.comports())
            for port in ports:
                info = BoardDetector._analyze_port(port)
                if info:
                    results.append(info)
        except Exception as e:
            logger.error(f"Błąd podczas wykrywania płytek: {e}")
        
        return results
    
    @staticmethod
    def _analyze_port(port) -> Optional[Dict[str, Any]]:
        """Analizuje pojedynczy port"""
        vid = getattr(port, "vid", None)
        pid = getattr(port, "pid", None)
        
        if vid is None or pid is None:
            return None
        
        vid_hex = f"{vid:04x}"
        pid_hex = f"{pid:04x}"
        vidpid = f"{vid_hex}:{pid_hex}"
        
        # Szukaj w bazie
        board_info = BOARD_DATABASE.get(vidpid)
        
        if board_info:
            # Sprawdź czy to ESP - może być kilka wariantów
            fqbn = board_info["fqbn"]
            if "esp32" in fqbn and "esp32:esp32:esp32" in fqbn:
                # To ogólny ESP32 - zaproponujemy wybór wariantu
                return {
                    "port": port.device,
                    "vid": vid_hex,
                    "pid": pid_hex,
                    "vidpid": vidpid,
                    "description": port.description,
                    "manufacturer": port.manufacturer,
                    "hwid": port.hwid,
                    "detected": board_info,
                    "is_esp_family": True,
                    "possible_fqbns": list(ESP32_VARIANTS.keys()),
                    "confidence": board_info["confidence"]
                }
            else:
                # Konkretna płytka
                return {
                    "port": port.device,
                    "vid": vid_hex,
                    "pid": pid_hex,
                    "vidpid": vidpid,
                    "description": port.description,
                    "manufacturer": port.manufacturer,
                    "hwid": port.hwid,
                    "detected": board_info,
                    "is_esp_family": False,
                    "confidence": board_info["confidence"]
                }
        
        # Nieznana płytka - zwróć podstawowe info
        return {
            "port": port.device,
            "vid": vid_hex,
            "pid": pid_hex,
            "vidpid": vidpid,
            "description": port.description,
            "manufacturer": port.manufacturer,
            "hwid": port.hwid,
            "detected": None,
            "confidence": 0
        }

class AutoFQBNSelector:
    """Automatyczny wybór FQBN z interfejsem użytkownika"""
    
    def __init__(self, parent, settings: SettingsManager, theme: dict):
        self.parent = parent
        self.settings = settings
        self.theme = theme
    
    def detect_and_ask(self, port: str) -> Optional[str]:
        """
        Główna metoda - wykrywa płytkę na porcie i pyta użytkownika.
        Zwraca wybrany FQBN lub None.
        """
        # 1) Wykryj płytkę
        board_info = BoardDetector.detect_from_port(port)
        
        if not board_info:
            # Nie wykryto - pytaj czy ręcznie wybrać
            return self._ask_manual_selection(port)
        
        # 2) Mamy informacje - pokaż okienko
        return self._show_selection_dialog(board_info)
    
    def _show_selection_dialog(self, board_info: dict) -> Optional[str]:
        """Pokazuje okienko wyboru płytki"""
        win = tk.Toplevel(self.parent)
        win.title("Wykryto płytkę - wybierz FQBN")
        win.geometry("600x450")
        win.configure(bg=self.theme['bg'])
        win.transient(self.parent)
        win.grab_set()
        
        # Nagłówek z info o porcie
        header = tk.Frame(win, bg=self.theme['bg2'])
        header.pack(fill='x', padx=10, pady=10)
        
        tk.Label(header, text=f"Port: {board_info['port']}", 
                bg=self.theme['bg2'], fg=self.theme['fg'],
                font=('Segoe UI', 12, 'bold')).pack(anchor='w')
        
        tk.Label(header, text=f"VID:PID: {board_info['vid']}:{board_info['pid']}",
                bg=self.theme['bg2'], fg=self.theme['fg2']).pack(anchor='w')
        
        if board_info['description']:
            tk.Label(header, text=f"Opis: {board_info['description']}",
                    bg=self.theme['bg2'], fg=self.theme['fg2']).pack(anchor='w')
        
        # Sekcja wykrytej płytki
        if board_info['detected']:
            detected = board_info['detected']
            conf = detected['confidence']
            
            conf_color = "#4caf50" if conf >= 80 else "#ff9800" if conf >= 50 else "#f44336"
            
            detect_frame = tk.LabelFrame(win, text="✅ WYKRYTO PŁYTKĘ",
                                        bg=self.theme['bg'], fg=self.theme['fg'],
                                        font=('Segoe UI', 10, 'bold'))
            detect_frame.pack(fill='x', padx=10, pady=10)
            
            tk.Label(detect_frame, text=f"{detected['name']}",
                    bg=self.theme['bg'], fg=self.theme['fg'],
                    font=('Segoe UI', 11, 'bold')).pack(anchor='w', padx=10, pady=5)
            
            tk.Label(detect_frame, text=f"Pewność: {conf}%",
                    bg=self.theme['bg'], fg=conf_color).pack(anchor='w', padx=10)
            
            tk.Label(detect_frame, text=f"Sugerowany FQBN: {detected['fqbn']}",
                    bg=self.theme['bg'], fg=self.theme['accent']).pack(anchor='w', padx=10, pady=5)
        
        # Wybór FQBN
        select_frame = tk.LabelFrame(win, text="🔧 Wybierz FQBN",
                                    bg=self.theme['bg'], fg=self.theme['fg'])
        select_frame.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Lista FQBN do wyboru
        fqbns = []
        
        if board_info['detected']:
            # Sugerowany na górze
            fqbns.append(("✨ " + board_info['detected']['name'], board_info['detected']['fqbn']))
        
        # FIX34: mostki USB-UART – alternatywy zaraz pod sugestią
        seen = {f for _, f in fqbns}
        names = {f: n for f, n in ESP32_VARIANTS.items()}
        names.update({"arduino:avr:uno": "Arduino UNO", "arduino:avr:nano": "Arduino Nano",
                      "esp8266:esp8266:generic": "ESP8266"})
        for alt in (board_info['detected'] or {}).get('alternatives', []):
            if alt not in seen:
                fqbns.append((f"  ↳ {names.get(alt, alt)}", alt))
                seen.add(alt)

        # ESP32 - dodaj wszystkie warianty
        if board_info.get('is_esp_family', False):
            for fqbn, name in ESP32_VARIANTS.items():
                if fqbn not in seen:
                    fqbns.append((f"  {name}", fqbn))
                    seen.add(fqbn)
        else:
            # Dodaj inne popularne płytki
            common_fqbns = [
                ("Arduino UNO", "arduino:avr:uno"),
                ("Arduino Nano", "arduino:avr:nano"),
                ("Arduino Mega", "arduino:avr:mega"),
                ("Arduino Leonardo", "arduino:avr:leonardo"),
                ("ESP32 (klasyczny)", "esp32:esp32:esp32"),
                ("ESP32-S2", "esp32:esp32:esp32s2"),
                ("ESP32-S3", "esp32:esp32:esp32s3"),
                ("ESP32-C3", "esp32:esp32:esp32c3"),
                ("ESP8266", "esp8266:esp8266:generic"),
                ("Raspberry Pi Pico", "rp2040:rp2040:rpipico"),
            ]
            for name, fqbn in common_fqbns:
                if fqbn not in seen:
                    fqbns.append((f"  {name}", fqbn))
                    seen.add(fqbn)
        
        # Listbox z FQBN
        list_frame = tk.Frame(select_frame, bg=self.theme['bg'])
        list_frame.pack(fill='both', expand=True, padx=10, pady=10)
        
        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side='right', fill='y')
        
        listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set,
                            bg=self.theme['bg2'], fg=self.theme['fg'],
                            selectbackground=self.theme['accent'],
                            selectforeground='white',
                            font=('Consolas', 10),
                            height=10)
        listbox.pack(side='left', fill='both', expand=True)
        
        scrollbar.config(command=listbox.yview)
        
        # Wypełnij listę
        selected_idx = 0
        for i, (display, fqbn) in enumerate(fqbns):
            listbox.insert('end', f"{display:30}   {fqbn}")
            if board_info['detected'] and fqbn == board_info['detected']['fqbn']:
                selected_idx = i
        
        listbox.selection_set(selected_idx)
        listbox.see(selected_idx)
        
        # Checkbox do zapamiętania wyboru
        remember_var = tk.BooleanVar(value=True)
        tk.Checkbutton(select_frame, text="Zapamiętaj ten wybór jako domyślny",
                      variable=remember_var,
                      bg=self.theme['bg'], fg=self.theme['fg'],
                      selectcolor=self.theme['bg2']).pack(anchor='w', padx=10, pady=5)
        
        # Przyciski
        btn_frame = tk.Frame(win, bg=self.theme['bg'])
        btn_frame.pack(fill='x', padx=10, pady=10)
        
        result = {"fqbn": None, "remember": False}
        
        def on_ok():
            sel = listbox.curselection()
            if sel:
                idx = sel[0]
                result["fqbn"] = fqbns[idx][1]
                result["remember"] = remember_var.get()
            win.destroy()
        
        def on_cancel():
            win.destroy()
        
        def on_manual():
            # Ręczne wpisanie FQBN
            manual = simpledialog.askstring(
                "Ręczne FQBN",
                "Wprowadź FQBN ręcznie (np. esp32:esp32:esp32):",
                parent=win,
                initialvalue=board_info['detected']['fqbn'] if board_info['detected'] else ""
            )
            if manual:
                result["fqbn"] = manual.strip()
                result["remember"] = remember_var.get()
            win.destroy()
        
        tk.Button(btn_frame, text="✅ Użyj wybranego",
                 command=on_ok,
                 bg=self.theme['accent'], fg='white',
                 padx=15, pady=5).pack(side='left', padx=5)
        
        tk.Button(btn_frame, text="✏️ Wpisz ręcznie",
                 command=on_manual,
                 bg=self.theme['bg2'], fg=self.theme['fg'],
                 padx=15, pady=5).pack(side='left', padx=5)
        
        tk.Button(btn_frame, text="❌ Anuluj",
                 command=on_cancel,
                 bg="#404040", fg=self.theme['fg'],
                 padx=15, pady=5).pack(side='right', padx=5)
        
        win.wait_window()
        
        if result["fqbn"] and result["remember"]:
            # Zapisz jako domyślny
            self.settings.set("default_fqbn", result["fqbn"])
            self.settings.save()
        
        return result["fqbn"]
    
    def _ask_manual_selection(self, port: str) -> Optional[str]:
        """Pyta o ręczny wybór gdy nie wykryto płytki"""
        # Najpierw pytaj czy w ogóle chce ustawiać
        ans = messagebox.askyesno(
            "Nie wykryto płytki",
            f"Nie udało się automatycznie wykryć płytki na porcie {port}.\n\n"
            "Czy chcesz ręcznie wybrać FQBN?"
        )
        
        if not ans:
            return None
        
        # Lista popularnych FQBN
        common_fqbns = [
            ("Arduino UNO", "arduino:avr:uno"),
            ("Arduino Nano", "arduino:avr:nano"),
            ("Arduino Mega", "arduino:avr:mega"),
            ("Arduino Leonardo", "arduino:avr:leonardo"),
            ("ESP32 (klasyczny)", "esp32:esp32:esp32"),
            ("ESP32-S2", "esp32:esp32:esp32s2"),
            ("ESP32-S3", "esp32:esp32:esp32s3"),
            ("ESP32-C3", "esp32:esp32:esp32c3"),
            ("ESP8266", "esp8266:esp8266:generic"),
            ("Raspberry Pi Pico", "rp2040:rp2040:rpipico"),
        ]
        
        win = tk.Toplevel(self.parent)
        win.title("Ręczny wybór FQBN")
        win.geometry("500x400")
        win.configure(bg=self.theme['bg'])
        win.transient(self.parent)
        win.grab_set()
        
        tk.Label(win, text=f"Port: {port}", 
                bg=self.theme['bg2'], fg=self.theme['fg'],
                font=('Segoe UI', 11, 'bold')).pack(fill='x', padx=10, pady=10)
        
        tk.Label(win, text="Wybierz FQBN z listy lub wpisz ręcznie:",
                bg=self.theme['bg'], fg=self.theme['fg']).pack(anchor='w', padx=10)
        
        list_frame = tk.Frame(win, bg=self.theme['bg'])
        list_frame.pack(fill='both', expand=True, padx=10, pady=10)
        
        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side='right', fill='y')
        
        listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set,
                            bg=self.theme['bg2'], fg=self.theme['fg'],
                            selectbackground=self.theme['accent'],
                            selectforeground='white',
                            font=('Consolas', 10),
                            height=10)
        listbox.pack(side='left', fill='both', expand=True)
        
        scrollbar.config(command=listbox.yview)
        
        for name, fqbn in common_fqbns:
            listbox.insert('end', f"{name:20}   {fqbn}")
        
        listbox.selection_set(0)
        
        remember_var = tk.BooleanVar(value=True)
        tk.Checkbutton(win, text="Zapamiętaj jako domyślny",
                      variable=remember_var,
                      bg=self.theme['bg'], fg=self.theme['fg'],
                      selectcolor=self.theme['bg2']).pack(anchor='w', padx=10)
        
        result = {"fqbn": None, "remember": False}
        
        def on_ok():
            sel = listbox.curselection()
            if sel:
                idx = sel[0]
                result["fqbn"] = common_fqbns[idx][1]
                result["remember"] = remember_var.get()
            win.destroy()
        
        def on_manual():
            manual = simpledialog.askstring(
                "Ręczne FQBN",
                "Wprowadź FQBN ręcznie (np. esp32:esp32:esp32):",
                parent=win
            )
            if manual:
                result["fqbn"] = manual.strip()
                result["remember"] = remember_var.get()
            win.destroy()
        
        def on_cancel():
            win.destroy()
        
        btn_frame = tk.Frame(win, bg=self.theme['bg'])
        btn_frame.pack(fill='x', padx=10, pady=10)
        
        tk.Button(btn_frame, text="✅ OK",
                 command=on_ok,
                 bg=self.theme['accent'], fg='white',
                 padx=15, pady=5).pack(side='left', padx=5)
        
        tk.Button(btn_frame, text="✏️ Wpisz ręcznie",
                 command=on_manual,
                 bg=self.theme['bg2'], fg=self.theme['fg'],
                 padx=15, pady=5).pack(side='left', padx=5)
        
        tk.Button(btn_frame, text="❌ Anuluj",
                 command=on_cancel,
                 bg="#404040", fg=self.theme['fg'],
                 padx=15, pady=5).pack(side='right', padx=5)
        
        win.wait_window()
        
        if result["fqbn"] and result["remember"]:
            self.settings.set("default_fqbn", result["fqbn"])
            self.settings.save()
        
        return result["fqbn"]            


# ============================================================================
# MONITOR PORTU SZEREGOWEGO - ZAJEBISTA WERSJA
# ============================================================================