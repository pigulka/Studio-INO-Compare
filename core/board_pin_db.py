#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/board_pin_db.py
====================

Rozszerzona baza pinów + facade `BoardPinDatabase` z cache'owaniem,
wsparciem dla większej liczby płytek i lepszą walidacją.

Obsługiwane płytki:
- Arduino UNO / NANO / MEGA 2560 (AVR)
- ESP32 (klasyczny, S2, S3, C3, C6)
- ESP8266
- Raspberry Pi Pico
- STM32 (podstawowe wsparcie)

Co zapewnia ten moduł:
- dataclass `PinInfo` (dla UI/analyzerów)
- dataclass `BoardPins` + rozszerzony słownik `BOARDS`
- funkcje: `get_board_for_fqbn()`, `classify_pin()`
- klasa-fasada: `BoardPinDatabase` z cache'owaniem
- metody walidacji dla pinów, ADC, peryferiów
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Set, Tuple, List


# -----------------------------------------------------------------------------
# Model: pojedynczy pin (dla UI / analyzerów)
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class PinInfo:
    """Informacje o pojedynczym pinie"""
    number: int
    name: str = ""
    kind: str = "gpio"          # gpio / analog / reserved / input_only / power
    note: str = ""
    functions: List[str] = field(default_factory=list)  # dostępne funkcje: PWM, ADC, DAC, itp.


# -----------------------------------------------------------------------------
# Model: profil płytki
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class BoardPins:
    """Profil pinów dla konkretnej płytki"""
    key: str
    name: str
    fqbn_prefix: Tuple[str, ...]       # vendor:arch:board (bez opcji)
    pin_min: int
    pin_max: int
    reserved: Set[int]
    input_only: Set[int]
    analog_map: Dict[str, int]
    pwm_pins: Set[int] = field(default_factory=set)      # piny obsługujące PWM
    adc_pins: Set[int] = field(default_factory=set)      # piny ADC
    dac_pins: Set[int] = field(default_factory=set)      # piny DAC (jeśli są)
    touch_pins: Set[int] = field(default_factory=set)    # piny dotykowe (ESP32)
    peripheral_map: Dict[str, Set[int]] = field(default_factory=dict)  # SPI, I2C, UART

    def normalize_fqbn(self, fqbn: str) -> str:
        """Zwraca znormalizowany FQBN (pierwsze 3 segmenty)"""
        if not fqbn:
            return ""
        parts = str(fqbn).split(":")
        if len(parts) >= 3:
            return ":".join(parts[:3])
        return str(fqbn)

    def is_match(self, fqbn: str) -> bool:
        """Sprawdza czy FQBN pasuje do profilu"""
        n = self.normalize_fqbn(fqbn)
        return any(n == p for p in self.fqbn_prefix)

    def pin_from_token(self, tok: str) -> Optional[int]:
        """
        Konwertuje token na numer pinu.
        Obsługuje: liczby, A0.., GPIO_NUM_XX
        """
        if tok is None:
            return None
        t = str(tok).strip()
        if not t:
            return None

        up = t.upper()
        
        # Analogowe piny (A0, A1, ...)
        if up in self.analog_map:
            return int(self.analog_map[up])
        
        # ESP32 style: GPIO_NUM_23, GPIO23, GPIO_23
        for prefix in ("GPIO_NUM_", "GPIO", "GPIO_"):
            if up.startswith(prefix):
                rest = up[len(prefix):]
                try:
                    return int(rest, 10)
                except ValueError:
                    pass

        # Czysta liczba (np. 13, 999, -1)
        try:
            return int(t, 10)
        except ValueError:
            return None

    def get_pin_functions(self, pin: int) -> List[str]:
        """Zwraca listę funkcji dostępnych na pinie"""
        functions = []
        if pin in self.pwm_pins:
            functions.append("PWM")
        if pin in self.adc_pins:
            functions.append("ADC")
        if pin in self.dac_pins:
            functions.append("DAC")
        if pin in self.touch_pins:
            functions.append("TOUCH")
        
        for peri, pins in self.peripheral_map.items():
            if pin in pins:
                functions.append(peri)
        
        return functions


# -----------------------------------------------------------------------------
# Helpery do generowania mapowań
# -----------------------------------------------------------------------------

def _avr_analog_map(first_analog_num: int, count: int) -> Dict[str, int]:
    """Generuje mapowanie A0..A{n} dla AVR"""
    return {f"A{i}": first_analog_num + i for i in range(count)}


def _esp32_pwm_pins() -> Set[int]:
    """Zwraca piny obsługujące PWM na ESP32"""
    return set(range(0, 34))  # Większość pinów GPIO może być PWM


def _esp32_adc_pins() -> Set[int]:
    """Zwraca piny ADC na ESP32"""
    return {32, 33, 34, 35, 36, 37, 38, 39}


def _esp32_touch_pins() -> Set[int]:
    """Zwraca piny dotykowe na ESP32"""
    return {0, 2, 4, 12, 13, 14, 15, 27, 32, 33}


# -----------------------------------------------------------------------------
# Baza płytek - ROZSZERZONA
# -----------------------------------------------------------------------------

BOARDS: Dict[str, BoardPins] = {
    # ===== ARDUINO AVR =====
    "uno": BoardPins(
        key="uno",
        name="Arduino UNO",
        fqbn_prefix=("arduino:avr:uno",),
        pin_min=0,
        pin_max=19,  # 0..13 + 14..19 (A0..A5)
        reserved=set(),
        input_only=set(),
        analog_map=_avr_analog_map(14, 6),
        pwm_pins={3, 5, 6, 9, 10, 11},
        adc_pins=set(range(14, 20)),  # A0-A5
        dac_pins=set(),
        peripheral_map={
            "SPI": {10, 11, 12, 13},  # SS, MOSI, MISO, SCK
            "I2C": {18, 19},           # SDA, SCL (A4, A5)
            "UART": {0, 1},             # RX, TX
        }
    ),
    "nano": BoardPins(
        key="nano",
        name="Arduino NANO",
        fqbn_prefix=("arduino:avr:nano",),
        pin_min=0,
        pin_max=19,
        reserved=set(),
        input_only=set(),
        analog_map=_avr_analog_map(14, 8),  # NANO ma A0-A7
        pwm_pins={3, 5, 6, 9, 10, 11},
        adc_pins=set(range(14, 22)),
        peripheral_map={
            "SPI": {10, 11, 12, 13},
            "I2C": {18, 19},  # A4, A5
            "UART": {0, 1},
        }
    ),
    "mega": BoardPins(
        key="mega",
        name="Arduino MEGA 2560",
        fqbn_prefix=("arduino:avr:mega", "arduino:avr:mega2560"),
        pin_min=0,
        pin_max=69,  # 0..53 + 54..69 (A0..A15)
        reserved=set(),
        input_only=set(),
        analog_map=_avr_analog_map(54, 16),
        pwm_pins=set(range(2, 14)) | {44, 45, 46},
        adc_pins=set(range(54, 70)),
        peripheral_map={
            "SPI": {50, 51, 52, 53},  # MISO, MOSI, SCK, SS
            "I2C": {20, 21},           # SDA, SCL
            "UART0": {0, 1},
            "UART1": {18, 19},
            "UART2": {16, 17},
            "UART3": {14, 15},
        }
    ),
    
    # ===== ESP32 FAMILY =====
    "esp32": BoardPins(
        key="esp32",
        name="ESP32 (classic)",
        fqbn_prefix=(
            "esp32:esp32:esp32",
            "esp32:esp32:esp32wroom",
            "esp32:esp32:esp32doit-devkit-v1",
        ),
        pin_min=0,
        pin_max=39,
        reserved={6, 7, 8, 9, 10, 11},   # SPI flash
        input_only={34, 35, 36, 39},
        analog_map={},
        pwm_pins=set(range(0, 34)),      # Większość pinów może być PWM
        adc_pins={32, 33, 34, 35, 36, 37, 38, 39},
        dac_pins={25, 26},                # DAC1, DAC2
        touch_pins={0, 2, 4, 12, 13, 14, 15, 27, 32, 33},
        peripheral_map={
            "SPI": {5, 18, 19, 23},       # VSPI
            "HSPI": {12, 13, 14, 15},      # HSPI
            "I2C": {21, 22},                # SDA, SCL (domyślnie)
            "UART0": {1, 3},                # TX0, RX0
            "UART1": {9, 10},                # TX1, RX1 (ale 9-10 to flash!)
            "UART2": {16, 17},               # TX2, RX2
        }
    ),
    "esp32s3": BoardPins(
        key="esp32s3",
        name="ESP32-S3",
        fqbn_prefix=("esp32:esp32:esp32s3",),
        pin_min=0,
        pin_max=49,
        reserved={6, 7, 8, 9, 10, 11, 20, 24, 28, 29, 30, 31, 46},
        input_only={46},
        analog_map={},
        pwm_pins=set(range(0, 50)) - {46},
        adc_pins=set(range(0, 20)),       # ADC1
        dac_pins=set(),
        touch_pins=set(range(0, 15)),      # Touch sensors
        peripheral_map={
            "SPI": {10, 11, 12, 13},
            "I2C": {1, 2},                  # SDA, SCL (często)
            "UART0": {43, 44},               # TX, RX (USB)
            "UART1": {15, 16},
        }
    ),
    "esp32c3": BoardPins(
        key="esp32c3",
        name="ESP32-C3",
        fqbn_prefix=("esp32:esp32:esp32c3",),
        pin_min=0,
        pin_max=22,
        reserved={0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11},  # Flash
        input_only=set(),
        analog_map={},
        pwm_pins=set(range(0, 23)),
        adc_pins=set(range(0, 6)),        # ADC1
        peripheral_map={
            "SPI": {10, 11, 12, 13},
            "I2C": {8, 9},
            "UART0": {20, 21},              # TX, RX
        }
    ),
    
    # ===== ESP8266 =====
    "esp8266": BoardPins(
        key="esp8266",
        name="ESP8266",
        fqbn_prefix=("esp8266:esp8266:generic",),
        pin_min=0,
        pin_max=16,
        reserved={1},  # TX pin często używany do debug
        input_only=set(),
        analog_map={"A0": 17},  # A0 to pin 17 (ADC)
        pwm_pins={0, 1, 2, 3, 4, 5, 12, 13, 14, 15, 16},
        adc_pins={17},
        peripheral_map={
            "SPI": {12, 13, 14, 15},  # MISO, MOSI, SCK, SS
            "I2C": {4, 5},             # SDA, SCL (często)
            "UART": {1, 3},            # TX, RX
        }
    ),
    
    # ===== Raspberry Pi Pico =====
    "pico": BoardPins(
        key="pico",
        name="Raspberry Pi Pico",
        fqbn_prefix=("rp2040:rp2040:rpipico",),
        pin_min=0,
        pin_max=29,
        reserved=set(),
        input_only=set(),
        analog_map={f"ADC{i}": 26 + i for i in range(4)},
        pwm_pins=set(range(0, 30)),    # Wszystkie piny mogą być PWM
        adc_pins={26, 27, 28, 29},
        dac_pins=set(),
        peripheral_map={
            "SPI0": {16, 17, 18, 19},
            "SPI1": {8, 9, 10, 11},
            "I2C0": {0, 1, 4, 5, 8, 9, 12, 13},
            "I2C1": {2, 3, 6, 7, 10, 11, 14, 15},
            "UART0": {0, 1, 12, 13},
            "UART1": {4, 5, 8, 9},
        }
    ),
    
    # ===== STM32 (podstawowe) =====
    "stm32f1": BoardPins(
        key="stm32f1",
        name="STM32F1 (Maple Mini)",
        fqbn_prefix=("STM32:stm32:GenF1",),
        pin_min=0,
        pin_max=47,  # PA0-PA15, PB0-PB15, PC0-PC15
        reserved=set(),
        input_only=set(),
        analog_map={f"A{i}": i for i in range(16)},  # Uproszczenie
        pwm_pins=set(range(0, 48)),   # Wiele pinów może być PWM
        adc_pins=set(range(0, 16)),   # PA0-PA15 to ADC
        peripheral_map={
            "SPI1": {4, 5, 6, 7},      # PA4-PA7
            "I2C1": {8, 9},             # PB8-PB9
            "UART1": {9, 10},            # PA9-PA10
        }
    ),
}


# -----------------------------------------------------------------------------
# Cache dla FQBN - poprawia wydajność
# -----------------------------------------------------------------------------

_fqbn_cache: Dict[str, Optional[BoardPins]] = {}
_pin_token_cache: Dict[str, Dict[str, Optional[int]]] = {}


def _get_cache_for_fqbn(fqbn: str) -> Dict[str, Optional[int]]:
    """Zwraca cache token->pin dla danego FQBN"""
    if fqbn not in _pin_token_cache:
        _pin_token_cache[fqbn] = {}
    return _pin_token_cache[fqbn]


# -----------------------------------------------------------------------------
# Funkcje API
# -----------------------------------------------------------------------------

def get_board_for_fqbn(fqbn: str) -> Optional[BoardPins]:
    """
    Zwraca BoardPins na podstawie FQBN (z opcjami lub bez).
    Wynik jest cache'owany.
    """
    if not fqbn:
        return None
    
    # Sprawdź cache
    if fqbn in _fqbn_cache:
        return _fqbn_cache[fqbn]
    
    # Normalizacja (pierwsze 3 segmenty)
    parts = str(fqbn).split(":")
    core = ":".join(parts[:3]) if len(parts) >= 3 else str(fqbn)
    
    # Szukaj w bazie
    for b in BOARDS.values():
        if b.is_match(core) or b.is_match(fqbn):
            _fqbn_cache[fqbn] = b
            return b
    
    _fqbn_cache[fqbn] = None
    return None


def classify_pin(board: BoardPins, pin: int) -> str:
    """
    Klasyfikuje pin: invalid / reserved / input_only / ok
    """
    if pin < board.pin_min or pin > board.pin_max:
        return "invalid"
    if pin in (board.reserved or set()):
        return "reserved"
    if pin in (board.input_only or set()):
        return "input_only"
    return "ok"


def clear_cache() -> None:
    """Czyści cache FQBN i tokenów"""
    _fqbn_cache.clear()
    _pin_token_cache.clear()


# -----------------------------------------------------------------------------
# Fasada zgodna z importami w projekcie
# -----------------------------------------------------------------------------

class BoardPinDatabase:
    """
    Fasada do walidacji w analizatorach.
    Z cache'owaniem i rozszerzonymi metodami walidacji.
    """
    
    # Aliasy dla kompatybilności
    BOARDS: Dict[str, BoardPins] = BOARDS

    @staticmethod
    def normalize_fqbn(fqbn: str) -> str:
        """Zwraca znormalizowany FQBN (pierwsze 3 segmenty)"""
        if not fqbn:
            return ""
        parts = str(fqbn).split(":")
        if len(parts) >= 3:
            return ":".join(parts[:3])
        return str(fqbn)

    @classmethod
    def get_board(cls, fqbn: str) -> Optional[BoardPins]:
        """Zwraca profil płytki dla FQBN (z cache'owaniem)"""
        return get_board_for_fqbn(fqbn)

    @classmethod
    def normalize_pin_token(cls, fqbn: str, token: str, defines: Optional[Dict[str, str]] = None) -> Optional[int]:
        """
        Zamienia token pinu na numer GPIO/Pin.
        Zwraca None jeśli token jest zmienną/wyrażeniem (nie da się ocenić bez parsera).
        
        Args:
            fqbn: FQBN płytki
            token: token do znormalizowania (np. "13", "A0", "GPIO_NUM_23")
            defines: opcjonalny słownik z #define (dla stałych użytkownika)
        """
        if token is None:
            return None
        
        t = str(token).strip()
        if not t:
            return None
        
        # Sprawdź cache
        cache = _get_cache_for_fqbn(fqbn)
        if t in cache:
            return cache[t]
        
        # Obsługa stałych zdefiniowanych przez użytkownika
        if defines and t in defines:
            val = defines[t].strip()
            # Rekurencyjnie, ale zabezpiecz przed cyklami
            if val and val != t:
                result = cls.normalize_pin_token(fqbn, val, defines)
                cache[t] = result
                return result
        
        # Usuń typowe rzutowania: (uint8_t)13, (int)A0
        if t.startswith("(") and ")" in t:
            t = t.split(")", 1)[1].strip()
            cache[t] = None  # Tymczasowo, żeby nie zapętlić
        
        # Stałe Arduino/ESP32, które są zależne od płytki
        up = t.upper()
        if up in ("LED_BUILTIN", "SDA", "SCL", "RX", "TX", "SS", "MOSI", "MISO", "SCK"):
            # Te stałe są zdefiniowane w variantach płytki
            # Nie możemy ich rozwiązać bez pełnego preprocesora
            cache[t] = None
            return None

        # ESP32 tokeny
        for prefix in ("GPIO_NUM_", "GPIO", "GPIO_"):
            if up.startswith(prefix):
                rest = up[len(prefix):]
                try:
                    result = int(rest, 10)
                    cache[t] = result
                    return result
                except ValueError:
                    pass

        board = cls.get_board(fqbn) or BOARDS.get("esp32")
        if board:
            result = board.pin_from_token(t)
            cache[t] = result
            return result
        
        cache[t] = None
        return None

    @classmethod
    def validate_gpio(cls, fqbn: str, gpio: int, mode_token: Optional[str] = None) -> Tuple[bool, str, str]:
        """
        Waliduje użycie pinu GPIO.
        
        Args:
            fqbn: FQBN płytki
            gpio: numer pinu
            mode_token: opcjonalny tryb (INPUT/OUTPUT)
        
        Returns:
            (ok, msg, level) gdzie level to "info" | "warning" | "error"
        """
        board = cls.get_board(fqbn) or BOARDS.get("esp32")
        if not board:
            return True, f"GPIO{gpio} (brak profilu płytki)", "warning"

        cls_ = classify_pin(board, gpio)

        if cls_ == "invalid":
            return False, f"Nieprawidłowy pin {gpio} dla {board.name} (zakres {board.pin_min}-{board.pin_max})", "error"
        
        if cls_ == "reserved":
            return True, f"Pin {gpio} jest zarezerwowany ({board.name}) – unikaj użycia", "warning"
        
        if cls_ == "input_only":
            if mode_token:
                m = str(mode_token).strip().replace(" ", "").upper()
                if "OUTPUT" in m:
                    return False, f"Pin {gpio} jest tylko-wejściowy ({board.name}) – nie może być OUTPUT", "error"
            return True, f"Pin {gpio} jest tylko-wejściowy ({board.name})", "warning"

        # Dodatkowa walidacja dla specyficznych funkcji
        functions = board.get_pin_functions(gpio)
        if mode_token:
            mode_upper = mode_token.upper()
            if "PWM" in functions and "ANALOGWRITE" in mode_upper:
                return True, f"Pin {gpio} obsługuje PWM", "info"
            if "ADC" not in functions and "ANALOGREAD" in mode_upper:
                return True, f"Pin {gpio} nie ma ADC - analogRead może nie działać", "warning"

        return True, f"Pin {gpio} OK ({board.name})", "info"

    @classmethod
    def validate_pwm(cls, fqbn: str, gpio: int) -> Tuple[bool, str, str]:
        """Sprawdza czy pin obsługuje PWM"""
        board = cls.get_board(fqbn)
        if not board:
            return True, "Brak profilu płytki", "warning"
        
        if gpio in board.pwm_pins:
            return True, f"Pin {gpio} obsługuje PWM", "info"
        else:
            return False, f"Pin {gpio} NIE obsługuje PWM na {board.name}", "error"

    @classmethod
    def validate_adc(cls, fqbn: str, gpio: int, adc_bits: Optional[int] = None) -> Tuple[bool, str, str]:
        """Sprawdza czy pin obsługuje ADC i czy rozdzielczość jest zgodna"""
        board = cls.get_board(fqbn)
        if not board:
            return True, "Brak profilu płytki", "warning"
        
        if gpio not in board.adc_pins:
            return False, f"Pin {gpio} NIE obsługuje ADC na {board.name}", "error"
        
        # Sprawdź rozdzielczość ADC dla różnych płytek
        adc_resolution = {
            "arduino:avr:uno": 10,
            "arduino:avr:nano": 10,
            "arduino:avr:mega": 10,
            "esp32:esp32:esp32": 12,
            "esp32:esp32:esp32s3": 12,
            "esp32:esp32:esp32c3": 12,
            "rp2040:rp2040:rpipico": 12,
        }
        
        if adc_bits:
            norm_fqbn = cls.normalize_fqbn(fqbn)
            expected = adc_resolution.get(norm_fqbn, 10)
            if adc_bits != expected:
                return False, f"ADC ma {adc_bits}-bit, ale płytka obsługuje {expected}-bit", "warning"
        
        return True, f"Pin {gpio} obsługuje ADC", "info"

    @classmethod
    def check_peripheral_conflict(cls, fqbn: str, gpio: int, used_peripherals: Set[str]) -> Tuple[bool, str, str]:
        """
        Sprawdza czy pin nie jest już używany przez inne peryferium.
        
        Args:
            fqbn: FQBN płytki
            gpio: numer pinu
            used_peripherals: zbiór już używanych peryferiów (np. {"SPI", "I2C"})
        """
        board = cls.get_board(fqbn)
        if not board or not board.peripheral_map:
            return True, "Brak danych o peryferiach", "info"
        
        conflicts = []
        for peri, pins in board.peripheral_map.items():
            if gpio in pins and peri in used_peripherals:
                conflicts.append(peri)
        
        if conflicts:
            return False, f"Pin {gpio} jest już używany przez: {', '.join(conflicts)}", "error"
        
        return True, "Brak konfliktów", "info"

    @classmethod
    def get_pin_info(cls, fqbn: str, gpio: int) -> PinInfo:
        """Zwraca szczegółowe informacje o pinie"""
        board = cls.get_board(fqbn) or BOARDS.get("esp32")
        if not board:
            return PinInfo(number=gpio, name=str(gpio), kind="unknown")
        
        # Określ kind
        if gpio < board.pin_min or gpio > board.pin_max:
            kind = "invalid"
        elif gpio in board.reserved:
            kind = "reserved"
        elif gpio in board.input_only:
            kind = "input_only"
        else:
            kind = "gpio"
            if gpio in board.adc_pins:
                kind = "analog"
        
        # Znajdź nazwę (jeśli to pin analogowy)
        name = str(gpio)
        for aname, num in board.analog_map.items():
            if num == gpio:
                name = aname
                break
        
        functions = board.get_pin_functions(gpio)
        
        return PinInfo(
            number=gpio,
            name=name,
            kind=kind,
            functions=functions,
            note=f"{board.name} pin {gpio}"
        )


# -----------------------------------------------------------------------------
# Eksportowane elementy
# -----------------------------------------------------------------------------

__all__ = [
    "PinInfo",
    "BoardPins",
    "BOARDS",
    "get_board_for_fqbn",
    "classify_pin",
    "clear_cache",
    "BoardPinDatabase",
]


# -----------------------------------------------------------------------------
# Przykład użycia (test)
# -----------------------------------------------------------------------------

if __name__ == "__main__":
    # Proste testy
    print("=" * 60)
    print("BoardPinDatabase - testy")
    print("=" * 60)
    
    # Test 1: Normalizacja pinów
    print("\n1. Normalizacja tokenów pinów:")
    tests = [
        ("esp32:esp32:esp32", "13"),
        ("esp32:esp32:esp32", "GPIO_NUM_23"),
        ("esp32:esp32:esp32", "GPIO23"),
        ("arduino:avr:uno", "A0"),
        ("arduino:avr:uno", "LED_BUILTIN"),
        ("esp32:esp32:esp32", "(uint8_t)13"),
    ]
    
    for fqbn, token in tests:
        result = BoardPinDatabase.normalize_pin_token(fqbn, token)
        print(f"  {fqbn:20} {token:15} -> {result}")
    
    # Test 2: Walidacja GPIO
    print("\n2. Walidacja GPIO:")
    tests = [
        ("arduino:avr:uno", 13, "OUTPUT"),
        ("arduino:avr:uno", 99, "OUTPUT"),
        ("esp32:esp32:esp32", 34, "OUTPUT"),  # input_only
        ("esp32:esp32:esp32", 25, "OUTPUT"),  # OK (z DAC)
        ("esp32:esp32:esp32", 6, "OUTPUT"),   # reserved
    ]
    
    for fqbn, gpio, mode in tests:
        ok, msg, level = BoardPinDatabase.validate_gpio(fqbn, gpio, mode)
        print(f"  {fqbn:20} GPIO{gpio:2} {mode:7} -> {level:7}: {msg}")
    
    # Test 3: Informacje o pinie
    print("\n3. Informacje o pinie:")
    for fqbn, gpio in [("arduino:avr:uno", 13), ("esp32:esp32:esp32", 25)]:
        info = BoardPinDatabase.get_pin_info(fqbn, gpio)
        print(f"  {fqbn:20} GPIO{gpio:2}: {info}")
    
    # Test 4: Sprawdzenie peryferiów
    print("\n4. Sprawdzenie konfliktów peryferiów:")
    ok, msg, level = BoardPinDatabase.check_peripheral_conflict(
        "arduino:avr:uno", 11, {"SPI"}
    )
    print(f"  UNO pin 11 ze SPI: {level}: {msg}")
    
    print("\n" + "=" * 60)