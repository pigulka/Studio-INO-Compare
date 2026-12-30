#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Auto-wydzielone z ui/main_window.py (FIX39)."""

from core.safe import swallow
import tkinter as tk
from tkinter import messagebox, simpledialog
import re
import os
import subprocess
from typing import Optional
import shutil
try:
    import serial.tools.list_ports
    import serial
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False
    # symulacja dla environment gdzie brak pyserial
    serial = None

from ui.dialogs.board_detector import BoardDetector

from core.config import Config
from core.logger import logger
from cli.arduino_cli import ArduinoCLIManager
# FIX33: importy brakujące po podziale monolitu (NameError w runtime)
from core.constants import ESP32_FQBN_LIST


class BoardMixin:
    """Płytka, FQBN i port: wybór portu, walidacja, wykrywanie chipa."""

    def _ui_select_fqbn(self) -> None:
        """UI: wybór płytki ESP32."""
        try:
            current = self._get_default_fqbn()
            new_fqbn = self._select_fqbn_dialog(current)
            if not new_fqbn:
                return

            self.settings.set("default_fqbn", new_fqbn)
            self.build_panel.append_output(f"✅ Ustawiono FQBN: {new_fqbn}")

        except Exception as e:
            messagebox.showerror("FQBN", f"Nie udało się ustawić FQBN.\n\n{e}")            
   

    # ============================================================================
    # ARDUINO CLI: COMPILE / UPLOAD
    # ============================================================================

    def _get_sketch_target(self) -> str:
        # 1) project_root
        try:
            if hasattr(self, 'project_root') and self.project_root and os.path.isdir(self.project_root):
                pr = os.path.abspath(str(self.project_root))

                # ❌ NIE kompiluj autosave jako sketch
                if os.path.basename(pr).lower() == "autosave" and ".arduino_editor" in pr.lower():
                    logger.warning("Pominięto autosave jako target")
                else:
                    return pr
        except Exception:
            swallow('main_window')

        # 2) aktywny plik
        try:
            p = self.editor.get_active_path()
            if p and os.path.exists(p):
                folder = os.path.dirname(p)

                # ❌ NIE kompiluj autosave jako sketch
                if os.path.basename(folder).lower() == "autosave" and ".arduino_editor" in folder.lower():
                    logger.warning("Pominięto autosave jako target")
                else:
                    return folder
        except Exception:
            swallow('main_window')

        # 3) current_file
        try:
            if self.current_file and os.path.exists(self.current_file):
                folder = os.path.dirname(self.current_file)
                return folder
        except Exception:
            swallow('main_window')

        # 4) temp_sketch
        code = ""
        try:
            code = self.editor.get_active_content() or ""
        except Exception:
            swallow('main_window')

        tmp_dir = Config.APP_DIR / "temp_sketch"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        ino_path = tmp_dir / "temp_sketch.ino"
        with open(ino_path, "w", encoding="utf-8", errors="ignore", newline="\n") as f:
            f.write(code)

        return str(tmp_dir)


   
    def _select_port_dialog(self) -> Optional[str]:
        """
        Pokazuje wybór portu COM
        """
        out = ""
        try:
            cli = ArduinoCLIManager()
            code, out = cli.run(["board", "list"], timeout=20)
        except Exception as e:
            out = f"ERROR: {e}"

        ports = []  # list of (COMx, label)

        for raw in out.splitlines():
            line = raw.strip()
            if not line:
                continue
            if line.lower().startswith("port"):
                continue

            m = re.match(r"^(COM\d+)\s+(.*)$", line, flags=re.I)
            if not m:
                continue

            com = m.group(1).upper()
            rest = m.group(2).strip()

            fqbn = ""
            fqbn_m = re.search(r"([a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+)", rest, flags=re.I)
            if fqbn_m:
                fqbn = fqbn_m.group(1)

            board_name = rest
            if fqbn:
                board_name = rest.split(fqbn)[0].strip()

            board_name = re.sub(r"\s{2,}", " ", board_name).strip()
            if len(board_name) > 40:
                board_name = board_name[:40] + "..."

            label = com
            if board_name:
                label += f" | {board_name}"
            if fqbn:
                label += f" | {fqbn}"

            ports.append((com, label))

        last = (self.settings.get("last_port", "") or "COM3").upper()

        if not ports:
            return simpledialog.askstring("Port COM", "Podaj port (np. COM7):", initialvalue=last)

        win = tk.Toplevel(self)
        win.title("Wybierz port COM")
        win.configure(bg=self.theme['bg'])
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()

        tk.Label(win, text="Wykryte porty (arduino-cli board list):", bg=self.theme['bg'], fg=self.theme['fg']).pack(
            padx=10, pady=(10, 5)
        )

        lb = tk.Listbox(
            win,
            height=min(12, len(ports)),
            width=85,
            bg=self.theme.get('bg', '#1e1e1e'),
            fg=self.theme.get('fg', '#d4d4d4'),
            selectbackground=self.theme.get('accent', '#007acc'),
            selectforeground='#ffffff',
            highlightthickness=1,
            highlightbackground=self.theme.get('border', '#3c3c3c'),
            relief='flat'
        )
        lb.pack(padx=10, pady=5)

        for com, label in ports:
            lb.insert("end", label)

        idx_last = None
        for i, (com, label) in enumerate(ports):
            if com == last:
                idx_last = i
                break

        if idx_last is not None:
            lb.selection_set(idx_last)
            lb.see(idx_last)
        else:
            lb.selection_set(0)

        chosen = {"port": None}

        def ok():
            sel = lb.curselection()
            if not sel:
                return
            com = ports[sel[0]][0]
            chosen["port"] = com
            win.destroy()

        def cancel():
            win.destroy()

        btns = tk.Frame(win, bg=self.theme['bg'])
        btns.pack(fill="x", padx=10, pady=(5, 10))

        tk.Button(btns, text="OK", command=ok, bg=self.theme['accent'], fg="white").pack(side="left", padx=5)
        tk.Button(btns, text="Anuluj", command=cancel, bg="#404040", fg=self.theme['fg']).pack(side="right", padx=5)

        win.wait_window()

        return chosen["port"]

    def _get_default_fqbn(self) -> str:
        """Zwraca aktualnie wybraną płytkę."""
        try:
            fqbn = str(self.settings.get("default_fqbn", "esp32:esp32:esp32") or "")
            if not fqbn.strip():
                fqbn = "esp32:esp32:esp32"
            return fqbn
        except Exception:
            return "esp32:esp32:esp32"
    def _validate_fqbn_before_upload(self, port: str, current_fqbn: str) -> str:
        """
        Sprawdza czy wybrany FQBN pasuje do wykrytej płytki.
        Jeśli nie - proponuje poprawkę.
        """
        # Wykryj płytkę
        board_info = BoardDetector.detect_from_port(port)
    
        if not board_info or not board_info['detected']:
            return current_fqbn  # Nie wykryto - zostawiamy obecny
    
        detected_fqbn = board_info['detected']['fqbn']
        detected_name = board_info['detected']['name']
    
        # Jeśli FQBN się zgadza - OK
        if detected_fqbn == current_fqbn:
            return current_fqbn
    
        # Sprawdź czy to ta sama rodzina ESP
        if "esp32" in current_fqbn and "esp32" in detected_fqbn:
            # To wciąż ESP32, ale inny wariant - ostrzeż
            ans = messagebox.askyesno(
                "⚠️ Niezgodność FQBN",
                f"Wybrano: {current_fqbn}\n"
                f"Wykryto: {detected_fqbn} ({detected_name})\n\n"
                f"Te płytki są różne! Upload prawdopodobnie się nie uda.\n\n"
                f"Czy chcesz automatycznie poprawić na {detected_fqbn}?"
            )
            if ans:
                return detected_fqbn
        else:
            # Całkiem inna płytka - ostrzeżenie
            ans = messagebox.askyesno(
                "❌ Całkowita niezgodność",
                f"Wybrano: {current_fqbn}\n"
                f"Wykryto: {detected_fqbn} ({detected_name})\n\n"
                f"To zupełnie inne płytki! Upload na pewno się nie uda.\n\n"
                f"Czy chcesz automatycznie poprawić na {detected_fqbn}?"
            )
            if ans:
                return detected_fqbn
    
        return current_fqbn


    def scan_and_fix_fqbn(self):
        """Ręczne skanowanie i dobieranie FQBN"""
        port = self._select_port_dialog()
        if not port:
            return
    
        board_info = BoardDetector.detect_from_port(port)
        if not board_info or not board_info['detected']:
            messagebox.showinfo("Nie wykryto", "Nie udało się wykryć płytki na tym porcie.")
            return
    
        current = self._get_default_fqbn()
        detected = board_info['detected']['fqbn']
    
        if current == detected:
            messagebox.showinfo("OK", f"FQBN jest poprawny: {current}")
            return
    
        ans = messagebox.askyesno(
            "Niezgodność FQBN",
            f"Aktualny: {current}\n"
            f"Wykryty:  {detected}\n\n"
            f"Czy zmienić na wykryty?"
        )
    
        if ans:
            self.settings.set("default_fqbn", detected)
            self.settings.save()
            self.build_panel.append_output(f"✅ Ustawiono FQBN: {detected}")


    def reset_fqbn(self):
        """Resetuje zapamiętany FQBN - wymusi ponowną detekcję"""
        self.settings.set("default_fqbn", "")
        self.settings.save()
        messagebox.showinfo("Reset FQBN", "Zapamiętany FQBN został usunięty.\nPrzy następnym uploadzie nastąpi ponowna detekcja.")    


    # ============================================================================
    # TA METODA MUSI BYĆ W KLASIE ArduinoEditor (na równi z upload_current)
    # ============================================================================

    def _handle_esp32_mismatch(self, port: str, log_text: str):
        """Obsługuje błąd niezgodności ESP32/ESP32-S3"""
        
        # Wyciągnij z logu jaki chip jest wykryty
        chip = "ESP32"
        match = re.search(r"This chip is (ESP32[-\w]+)", log_text, re.IGNORECASE)
        if match:
            chip = match.group(1).upper()
        
        # Mapuj na FQBN
        fqbn_map = {
            "ESP32-S3": "esp32:esp32:esp32s3",
            "ESP32-S2": "esp32:esp32:esp32s2",
            "ESP32-C3": "esp32:esp32:esp32c3",
            "ESP32-C6": "esp32:esp32:esp32c6",
            "ESP32-H2": "esp32:esp32:esp32h2",
            "ESP32": "esp32:esp32:esp32",
        }
        
        suggested = fqbn_map.get(chip, "esp32:esp32:esp32s3")
        current = self._get_default_fqbn()
        
        # Pokaż okno dialogowe
        ans = messagebox.askyesno(
            "🔧 Wykryto niezgodność ESP32",
            f"Upload na {port} się nie powiódł.\n\n"
            f"Wybrano FQBN: {current}\n"
            f"Wykryty chip: {chip}\n"
            f"Sugerowany FQBN: {suggested}\n\n"
            f"Czy automatycznie poprawić FQBN i spróbować ponownie?"
        )
        
        if ans:
            # Zapisz nowy FQBN
            self.settings.set("default_fqbn", suggested)
            self.settings.save()
            
            # Wyczyść panel i spróbuj ponownie
            self.build_panel.append_output(f"✅ Poprawiono FQBN na: {suggested}")
            self.build_panel.append_output("🔄 Ponawiam upload...")
            
            # Uruchom ponownie upload (opóźnione, żeby UI się odświeżył)
            self.after(1000, self.upload_current)
        else:
            self.build_panel.append_output("❌ Upload anulowany przez użytkownika")     
           
    def _select_fqbn_dialog(self, current: str) -> str | None:
        """Dialog wyboru płytki (FQBN)."""
        win = None
        try:
            win = tk.Toplevel(self)
            win.title("Wybierz płytkę (FQBN)")
            win.geometry("520x260")
            win.configure(bg=self.theme["bg"])
            win.transient(self)
            win.grab_set()

            tk.Label(
                win,
                text="Wybierz typ płytki ESP32:",
                bg=self.theme["bg"],
                fg=self.theme["fg"],
                font=("Segoe UI", 11, "bold")
            ).pack(pady=(12, 6))

            var = tk.StringVar(value=current)

            box = tk.Listbox(
                win,
                height=8,
                font=("Consolas", 11),
                bg=self.theme["bg2"],
                fg=self.theme["fg"],
                selectbackground=self.theme["accent"],
                selectforeground="white"
            )
            box.pack(fill="both", expand=True, padx=12, pady=8)

            # Wypełnij listę
            selected_index = 0
            for i, (name, fqbn) in enumerate(ESP32_FQBN_LIST):
                box.insert("end", f"{name:<18}   {fqbn}")
                if fqbn == current:
                    selected_index = i

            box.selection_set(selected_index)
            box.activate(selected_index)
            box.see(selected_index)

            out = {"fqbn": None}

            def ok():
                try:
                    sel = box.curselection()
                    if not sel:
                        return
                    idx = int(sel[0])
                    if 0 <= idx < len(ESP32_FQBN_LIST):  # POPRAWIONE: dodano sprawdzenie zakresu
                        out["fqbn"] = ESP32_FQBN_LIST[idx][1]
                except Exception:
                    out["fqbn"] = None
                win.destroy()

            def cancel():
                out["fqbn"] = None
                win.destroy()

            btns = tk.Frame(win, bg=self.theme["bg"])
            btns.pack(fill="x", padx=12, pady=(0, 12))

            tk.Button(
                btns, text="✅ OK",
                command=ok,
                bg=self.theme["accent"], fg="white"
            ).pack(side="right", padx=4)

            tk.Button(
                btns, text="❌ Anuluj",
                command=cancel,
                bg="#404040", fg=self.theme["fg"]
            ).pack(side="right", padx=4)

            win.wait_window()
            return out["fqbn"]

        except Exception as e:
            # FIX33: przy błędzie okno z grab_set() zostawało i blokowało aplikację
            logger.error(f"_select_fqbn_dialog: {e}")
            try:
                if win is not None:
                    win.grab_release()
                    win.destroy()
            except Exception:
                swallow('main_window')
            return None
           
           
    def _chip_to_fqbn(self, chip: str) -> str:
        """
        Mapuje wykryty chip (np. 'ESP32-S3') na FQBN Arduino-ESP32.
        """
        chip = (chip or "").upper().strip()

        # Normalizacja
        chip = chip.replace("_", "-").replace(" ", "-")

        if "ESP32-S3" in chip:
            return "esp32:esp32:esp32s3"
        if "ESP32-S2" in chip:
            return "esp32:esp32:esp32s2"
        if "ESP32-C3" in chip:
            return "esp32:esp32:esp32c3"
        if "ESP32-C6" in chip:
            return "esp32:esp32:esp32c6"
        if "ESP32-H2" in chip:
            return "esp32:esp32:esp32h2"
        if chip == "ESP32" or "ESP32" in chip:
            return "esp32:esp32:esp32"

        # ESP8266
        if "ESP8266" in chip:
            return "esp8266:esp8266:generic"

        return ""


    def _detect_chip_from_upload_log(self, log_text: str) -> str:
        """
        Próbuje wyciągnąć chip z logu uploadu.
        Obsługuje m.in. błąd:
        'This chip is ESP32-S3, not ESP32'
        oraz fragment:
        'Connected to ESP32-S3 on COM4'
        """
        txt = log_text or ""

        # 1) Najmocniejszy przypadek: fatal error
        m = re.search(r"This chip is\s+(ESP32[-\w]+)\s*,\s*not", txt, re.IGNORECASE)
        if m:
            return m.group(1).upper()

        # 2) esptool: Connected to ESP32-S3 on COM4
        m = re.search(r"Connected to\s+(ESP32[-\w]+)\s+on", txt, re.IGNORECASE)
        if m:
            return m.group(1).upper()

        # 3) Chip type: ESP32-S3
        m = re.search(r"Chip type:\s*(ESP32[-\w]+)", txt, re.IGNORECASE)
        if m:
            return m.group(1).upper()

        # 4) ESP8266
        if "ESP8266" in txt.upper():
            return "ESP8266"

        return ""


    def _detect_chip_by_esptool(self, port: str) -> str:
        """
        Próbuje wykryć chip ESP przez esptool chip_id.
        Zwraca np: 'ESP32-S3', 'ESP32', 'ESP8266' albo ''.
        """
        port = (port or "").strip()
        if not port or port.startswith("-"):
            return ""

        # Spróbuj znaleźć esptool.exe
        esptool = shutil.which("esptool.exe") or shutil.which("esptool")
        if not esptool:
            # jeśli masz w Arduino15:
            # C:\Users\...\Arduino15\packages\esp32\tools\esptool_py\5.1.0\esptool.exe
            # -> możesz dodać fallback z Twojego systemu
            return ""

        try:
            cmd = [esptool, "--port", port, "chip_id"]
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
            out = (p.stdout or "") + "\n" + (p.stderr or "")
            outU = out.upper()

            # esptool zwykle pisze:
            # "Detecting chip type... ESP32-S3"
            m = re.search(r"DETECTING CHIP TYPE\.\.\.\s*(ESP32[-\w]+)", outU)
            if m:
                return m.group(1)

            # albo:
            # "Chip type: ESP32-S3"
            m = re.search(r"CHIP TYPE:\s*(ESP32[-\w]+)", outU)
            if m:
                return m.group(1)

            # ESP8266 czasem:
            if "ESP8266" in outU:
                return "ESP8266"

            return ""

        except Exception:
            return ""


    def _handle_upload_failed_autodetect(self, port: str, log_text: str) -> None:
        """
        Wywołuj to w miejscu, gdzie upload zakończył się błędem.
        """
        # 1) Najpierw spróbuj z logu
        chip = self._detect_chip_from_upload_log(log_text)

        # 2) Jeśli log nic nie mówi → spróbuj esptool chip_id
        if not chip:
            chip = self._detect_chip_by_esptool(port)

        if not chip:
            # Tu w przyszłości dodamy wykrywanie UNO/NANO po VID/PID
            messagebox.showwarning(
                "Upload nieudany",
                "Upload się nie udał.\n\n"
                "Nie udało się automatycznie wykryć układu.\n"
                "Jeśli to UNO/Nano/Mega — musimy dodać obsługę AVR."
            )
            return

        # 3) Jeśli mamy chip → proponujemy FQBN
        suggested = self._chip_to_fqbn(chip)

        if not suggested:
            messagebox.showinfo(
                "Wykryto układ",
                f"Wykryto: {chip}\n\n"
                "Nie mam jeszcze mapowania FQBN dla tego układu."
            )
            return

        # 4) Jeśli FQBN różny od aktualnego → pytamy
        current = self.settings.get("default_fqbn", "") or ""
        if current.strip() == suggested.strip():
            messagebox.showinfo(
                "Wykryto układ",
                f"Wykryto: {chip}\n\n"
                f"FQBN już jest ustawiony poprawnie:\n{suggested}"
            )
            return

        ok = messagebox.askyesno(
            "Wykryto inny układ",
            f"Wykryto: {chip}\n\n"
            f"Obecny FQBN:\n{current or '(brak)'}\n\n"
            f"Sugerowany FQBN:\n{suggested}\n\n"
            "Czy ustawić nowy FQBN automatycznie?"
        )

        if ok:
            self.settings.set("default_fqbn", suggested)
            self.settings.save()
            self.set_status(f"FQBN ustawiono automatycznie: {suggested}")
           
           
    def _maybe_autodetect_fqbn_for_port(self, port: str, current_fqbn: str) -> str:
        """
        Pyta usera czy zrobić autodetekcję płytki na podstawie portu.
        Jeśli TAK -> próbuje wykryć i zwraca nowy FQBN.
        Jeśli NIE -> zostawia current_fqbn.
        """
        try:
            from tkinter import messagebox
        except Exception:
            return current_fqbn

        # pytanie
        try:
            ans = messagebox.askyesno(
                "Autodetekcja płytki",
                f"Czy wykryć automatycznie płytkę dla portu {port}?\n\n"
                f"Aktualny FQBN:\n{current_fqbn}"
            )
        except Exception:
            return current_fqbn

        if not ans:
            return current_fqbn

        # wykonaj detekcję
        try:
            detected_fqbn, detected_info = self._detect_board_fqbn_from_port(port)
        except Exception as e:
            try:
                messagebox.showwarning("Autodetekcja", f"Nie udało się wykryć płytki.\n\n{e}")
            except Exception:
                swallow('main_window')
            return current_fqbn

        if not detected_fqbn:
            try:
                messagebox.showinfo(
                    "Autodetekcja",
                    "Nie udało się jednoznacznie wykryć płytki.\n"
                    "Zostawiam FQBN z menu."
                )
            except Exception:
                swallow('main_window')
            return current_fqbn

        # pokaż wynik
        try:
            ok = messagebox.askyesno(
                "Wykryto płytkę",
                f"Wykryto:\n{detected_info}\n\n"
                f"Proponowany FQBN:\n{detected_fqbn}\n\n"
                f"Czy użyć tego FQBN?"
            )
        except Exception:
            ok = True

        if ok:
            try:
                self.settings.set("default_fqbn", detected_fqbn)
            except Exception:
                swallow('main_window')
            return detected_fqbn

        return current_fqbn

    def _detect_board_fqbn_from_port(self, port: str) -> tuple[str | None, str]:
        """
        Próbuje wykryć typ płytki na podstawie portu.

        Zwraca:
        - (fqbn, opis)
        - (None, opis) jeśli brak pewności
        """

        # 1) ESP32/ESP8266 -> najpewniejsze: esptool chip_id
        fqbn, info = self._detect_esp_chip_with_esptool(port)
        if fqbn:
            return fqbn, info

        # 2) AVR (UNO/NANO/MEGA) -> po VID/PID
        fqbn, info = self._detect_avr_by_vid_pid(port)
        if fqbn:
            return fqbn, info

        return None, "Nie rozpoznano urządzenia"
       
    def _detect_esp_chip_with_esptool(self, port: str) -> tuple[str | None, str]:
        """
        Próbuje wykryć ESP przez:
        esptool.exe --port COMx chip_id
        """

        # ścieżka do esptool.exe (z Arduino15)
        # UWAGA: tu jest uproszczenie, ale działa w praktyce.
        # Jak chcesz, potem zrobimy lepsze wyszukiwanie po Arduino15.
        possible = [
            os.path.expandvars(r"%LOCALAPPDATA%\Arduino15\packages\esp32\tools\esptool_py\5.1.0\esptool.exe"),
            os.path.expandvars(r"%LOCALAPPDATA%\Arduino15\packages\esp8266\tools\esptool\0.4.13\esptool.exe"),
        ]

        esptool_path = None
        for p in possible:
            if os.path.exists(p):
                esptool_path = p
                break

        if not esptool_path:
            return None, "Brak esptool.exe (ESP32/ESP8266)"

        if not port or str(port).startswith("-"):
            return None, "esptool chip_id: nieprawidłowa nazwa portu"
        try:
            cmd = [esptool_path, "--port", port, "chip_id"]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
            out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        except Exception:
            return None, "esptool chip_id: błąd wykonania"

        out_low = out.lower()

        # typy ESP
        if "esp32-s3" in out_low:
            return "esp32:esp32:esp32s3", "ESP32-S3 (wykryto przez esptool)"
        if "esp32-c3" in out_low:
            return "esp32:esp32:esp32c3", "ESP32-C3 (wykryto przez esptool)"
        if "esp32" in out_low:
            return "esp32:esp32:esp32", "ESP32 (wykryto przez esptool)"
        if "esp8266" in out_low:
            return "esp8266:esp8266:generic", "ESP8266 (wykryto przez esptool)"

        return None, "Nie wykryto ESP przez esptool"
       
    def _detect_avr_by_vid_pid(self, port: str) -> tuple[str | None, str]:
        """
        Próbuje wykryć AVR UNO/NANO/MEGA po VID/PID portu COM.
        """
        if not HAS_PYSERIAL:
            return None, "Brak pyserial"
            
        try:
            import serial.tools.list_ports
        except Exception:
            return None, "Brak pyserial"

        for p in serial.tools.list_ports.comports():
            if p.device != port:
                continue

            vid = getattr(p, "vid", None)
            pid = getattr(p, "pid", None)

            if vid is None or pid is None:
                return None, f"{port}: brak VID/PID"

            vidpid = f"{vid:04x}:{pid:04x}"

            # Arduino oryginały
            if vidpid == "2341:0043":
                return "arduino:avr:uno", f"Arduino UNO (VID/PID {vidpid})"
            if vidpid == "2341:0010":
                return "arduino:avr:mega", f"Arduino MEGA (VID/PID {vidpid})"

            # CH340 (klony UNO/NANO)
            if vidpid in ("1a86:7523", "1a86:5523"):
                return "arduino:avr:nano", f"CH340 -> zwykle Nano/UNO (VID/PID {vidpid})"

            # CP2102 (często ESP, ale czasem AVR)
            if vidpid == "10c4:ea60":
                return None, f"CP2102 (VID/PID {vidpid}) - niepewne"

            return None, f"Nieznany VID/PID: {vidpid}"

        return None, "Nie znaleziono portu"
