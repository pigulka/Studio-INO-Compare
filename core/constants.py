#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stałe i regexy (wydzielone z monolitu R50)"""

import re

TYPE_SIZES = {
    'AVR': {'char':1, 'byte':1, 'bool':1, 'int':2, 'long':4, 'float':4, 'double':4,
            'uint8_t':1, 'uint16_t':2, 'uint32_t':4, 'String':6},
    'ESP32': {'char':1, 'byte':1, 'bool':1, 'int':4, 'long':4, 'float':4, 'double':8,
              'uint8_t':1, 'uint16_t':2, 'uint32_t':4, 'String':12},
}

MEMORY = {
    'AVR': {'ram': 2048, 'flash': 32768, 'name': 'Arduino UNO/Nano'},
    'AVR_MEGA': {'ram': 8192, 'flash': 262144, 'name': 'Arduino Mega'},
    'ESP8266': {'ram': 81920, 'flash': 4194304, 'name': 'ESP8266'},
    'ESP32': {'ram': 327680, 'flash': 4194304, 'name': 'ESP32'},
}

KEYWORDS = {
    'control': ['if', 'else', 'for', 'while', 'do', 'switch', 'case', 'break',
                'continue', 'return', 'goto', 'default'],
    'types': ['void', 'bool', 'boolean', 'char', 'byte', 'int', 'long', 'float',
              'double', 'String', 'uint8_t', 'uint16_t', 'uint32_t', 'int8_t',
              'int16_t', 'int32_t', 'static', 'const', 'volatile', 'unsigned',
              'signed', 'struct', 'enum', 'typedef'],
    'funcs': ['setup', 'loop', 'pinMode', 'digitalWrite', 'digitalRead',
              'analogRead', 'analogWrite', 'delay', 'millis', 'micros',
              'Serial', 'begin', 'print', 'println', 'read', 'write',
              'available', 'attachInterrupt', 'detachInterrupt', 'tone',
              'noTone', 'pulseIn', 'shiftOut', 'shiftIn', 'map', 'constrain',
              'min', 'max', 'abs', 'pow', 'sqrt'],
    'consts': ['HIGH', 'LOW', 'INPUT', 'OUTPUT', 'INPUT_PULLUP', 'LED_BUILTIN',
               'true', 'false', 'NULL', 'PI', 'HALF_PI', 'TWO_PI', 'RISING',
               'FALLING', 'CHANGE'],
}

ANSI_RE = re.compile(r'\x1B\[[0-?]*[ -/]*[@-~]')

ESP32_FQBN_LIST = [
    ("ESP32 (klasyczny)", "esp32:esp32:esp32"),
    ("ESP32-S2",          "esp32:esp32:esp32s2"),
    ("ESP32-S3",          "esp32:esp32:esp32s3"),
    ("ESP32-C3",          "esp32:esp32:esp32c3"),
    ("ESP32-C6",          "esp32:esp32:esp32c6"),
]

BOARD_DATABASE = {
    # ===== ARDUINO ORYGINALNE =====
    "2341:0043": {"fqbn": "arduino:avr:uno", "name": "Arduino UNO (oryginalne)", "confidence": 95},
    "2341:0001": {"fqbn": "arduino:avr:uno", "name": "Arduino UNO (oryginalne)", "confidence": 95},
    "2341:0010": {"fqbn": "arduino:avr:mega", "name": "Arduino Mega 2560 (oryginalne)", "confidence": 95},
    "2341:0042": {"fqbn": "arduino:avr:mega", "name": "Arduino Mega 2560 (oryginalne)", "confidence": 95},
    "2341:8036": {"fqbn": "arduino:avr:leonardo", "name": "Arduino Leonardo", "confidence": 90},
    "2341:0036": {"fqbn": "arduino:avr:leonardo", "name": "Arduino Leonardo", "confidence": 90},
    "2341:8043": {"fqbn": "arduino:avr:nano", "name": "Arduino Nano (oryginalne)", "confidence": 90},
    "2341:0058": {"fqbn": "arduino:avr:nano", "name": "Arduino Nano Every", "confidence": 85},
    
    # ===== CH340 (klony UNO/NANO) =====
    # FIX34: CH340/CP210x/FTDI to uniwersalne mostki USB-UART – ten sam VID:PID
    # mają klony Arduino, ESP8266 i ESP32. Zamiast nadpisywać wpis (duplikat
    # klucza w słowniku), podajemy główną propozycję + alternatywy do wyboru.
    "1a86:7523": {"fqbn": "arduino:avr:nano", "name": "Mostek CH340 (klon Nano/UNO, ESP8266, ESP32)",
                  "confidence": 45, "alternatives": ["arduino:avr:uno", "esp8266:esp8266:generic", "esp32:esp32:esp32"]},
    "1a86:5523": {"fqbn": "arduino:avr:uno", "name": "Arduino UNO/NANO klon (CH340)", "confidence": 80},
    "1a86:55d4": {"fqbn": "esp32:esp32:esp32c3", "name": "ESP32-C3 (CH340)", "confidence": 75},
    "1a86:7522": {"fqbn": "arduino:avr:nano", "name": "Arduino NANO klon (CH340G)", "confidence": 80},
    
    # ===== CP210x (często ESP8266/ESP32) =====
    "10c4:ea60": {"fqbn": "esp32:esp32:esp32", "name": "Mostek CP210x (ESP32 / ESP8266)",
                  "confidence": 50, "alternatives": ["esp8266:esp8266:generic"]},
    "10c4:ea70": {"fqbn": "esp32:esp32:esp32", "name": "ESP32 (CP210x)", "confidence": 70},
    
    # ===== FTDI =====
    "0403:6001": {"fqbn": "arduino:avr:pro", "name": "Mostek FTDI (Pro Mini, ESP8266)",
                  "confidence": 50, "alternatives": ["esp8266:esp8266:generic"]},
    "0403:6015": {"fqbn": "arduino:avr:pro", "name": "Arduino Pro Mini (FTDI)", "confidence": 70},
    "0403:6010": {"fqbn": "arduino:avr:uno", "name": "Arduino UNO (FTDI)", "confidence": 65},
    
    # ===== ESP32 - natywne USB =====
    "303a:1001": {"fqbn": "esp32:esp32:esp32s3", "name": "ESP32-S3 (USB CDC)", "confidence": 90},
    "303a:0002": {"fqbn": "esp32:esp32:esp32s2", "name": "ESP32-S2 (USB CDC)", "confidence": 90},
    "303a:0001": {"fqbn": "esp32:esp32:esp32", "name": "ESP32 (USB)", "confidence": 80},
    "303a:000a": {"fqbn": "esp32:esp32:esp32c6", "name": "ESP32-C6 (USB)", "confidence": 85},
    "303a:0007": {"fqbn": "esp32:esp32:esp32h2", "name": "ESP32-H2 (USB)", "confidence": 85},
    "303a:0420": {"fqbn": "esp32:esp32:esp32", "name": "ESP32 (USB)", "confidence": 75},
    
    # ===== Raspberry Pi Pico =====
    "2e8a:0003": {"fqbn": "rp2040:rp2040:rpipico", "name": "Raspberry Pi Pico", "confidence": 90},
    "2e8a:000a": {"fqbn": "rp2040:rp2040:rpipico", "name": "Raspberry Pi Pico W", "confidence": 90},
    
    # ===== STM32 =====
    "0483:5740": {"fqbn": "STM32:stm32:GenF1", "name": "STM32 (Maple Mini)", "confidence": 70},
    "0483:df11": {"fqbn": "STM32:stm32:GenF1", "name": "STM32 (DFU mode)", "confidence": 60},
}

ESP32_VARIANTS = {
    "esp32:esp32:esp32": "ESP32 (klasyczny)",
    "esp32:esp32:esp32s2": "ESP32-S2",
    "esp32:esp32:esp32s3": "ESP32-S3", 
    "esp32:esp32:esp32c3": "ESP32-C3",
    "esp32:esp32:esp32c6": "ESP32-C6",
    "esp32:esp32:esp32h2": "ESP32-H2",
}
