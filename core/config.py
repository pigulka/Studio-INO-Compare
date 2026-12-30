#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – core.config."""

from core.safe import swallow
import os
import sys
import json
import threading
import logging
import time
from typing import Any
from pathlib import Path

class Config:
    """Centralna konfiguracja aplikacji"""
    HIGHLIGHT_DELAY_MS = 100
    SETTINGS_SAVE_DELAY_MS = 500
    ANALYSIS_DEBOUNCE_MS = 500
    AUTOSAVE_INTERVAL_MS = 60000
    MAX_RECENT_FILES = 10
    MAX_UNDO_STEPS = 100
    MAX_AUTOSAVE_FILES = 5
    DEFAULT_WINDOW_WIDTH = 1500
    DEFAULT_WINDOW_HEIGHT = 900
    MIN_FONT_SIZE = 6
    MAX_FONT_SIZE = 32
    APP_DIR = Path.home() / '.arduino_editor'
    SETTINGS_FILE = APP_DIR / 'settings.json'
    AUTOSAVE_DIR = APP_DIR / 'autosave'
    LOG_DIR = APP_DIR / 'logs'
    BUILD_LOG_DIR = LOG_DIR / 'build'
    LOG_FILE = APP_DIR / 'arduino_editor.log'


# ===================== ARDUINO (DATA DIRS) =====================
if sys.platform.startswith("win"):
    ARDUINO15_DIR = Path(os.path.expandvars(r"%LOCALAPPDATA%")) / "Arduino15"
    ARDUINO_USER_DIR = Path(os.path.expandvars(r"%USERPROFILE%")) / "Documents" / "Arduino"
else:
    ARDUINO15_DIR = Path.home() / ".arduino15"
    ARDUINO_USER_DIR = Path.home() / "Arduino"
   
ARDUINO_LIBS_DIR = ARDUINO_USER_DIR / "libraries"
DEFAULT_IMPORT_ROOT = Path.home() / "Desktop"

ESP32_FQBN_LIST = [
    ("ESP32 (klasyczny)", "esp32:esp32:esp32"),
    ("ESP32-S2",          "esp32:esp32:esp32s2"),
    ("ESP32-S3",          "esp32:esp32:esp32s3"),
    ("ESP32-C3",          "esp32:esp32:esp32c3"),
    ("ESP32-C6",          "esp32:esp32:esp32c6"),
]

# ============================================================================
# LOGGER
# ============================================================================

Config.APP_DIR.mkdir(parents=True, exist_ok=True)
Config.LOG_DIR.mkdir(parents=True, exist_ok=True)
Config.AUTOSAVE_DIR.mkdir(parents=True, exist_ok=True)
Config.BUILD_LOG_DIR.mkdir(exist_ok=True, parents=True)

def _setup_logging() -> None:
    """Jedyna konfiguracja logowania: rotowany plik (2 MB x 3) + konsola.

    Domyślnie INFO. Zmienna STUDIOINO_DEBUG=1 włącza DEBUG.
    Idempotentna – kolejne importy nie dokładają handlerów.
    """
    root = logging.getLogger()
    if getattr(root, "_studioino_configured", False):
        return
    from logging.handlers import RotatingFileHandler
    level = logging.DEBUG if os.environ.get("STUDIOINO_DEBUG") == "1" else logging.INFO
    fmt = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    handlers = []
    try:
        fh = RotatingFileHandler(Config.LOG_FILE, maxBytes=2 * 1024 * 1024,
                                 backupCount=3, encoding='utf-8')
        fh.setFormatter(fmt)
        handlers.append(fh)
    except Exception:
        pass  # brak zapisu do pliku nie może blokować startu aplikacji
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    handlers.append(sh)
    root.setLevel(level)
    for h in handlers:
        root.addHandler(h)
    root._studioino_configured = True


_setup_logging()
logger = logging.getLogger('ArduinoEditor')


# ============================================================================
# STRUKTURY DANYCH (bez zmian)
# ============================================================================

class SettingsManager:
    MODEL_FIXES = {
        'gpt-4-mini': 'gpt-4o-mini', 'gpt4o-mini': 'gpt-4o-mini', 'gpt-4o mini': 'gpt-4o-mini',
        'gpt-5.4 mini': 'gpt-5.4-mini', 'gpt5-mini': 'gpt-5-mini',
    }

    DEFAULT = {
        'window_geometry': f'{Config.DEFAULT_WINDOW_WIDTH}x{Config.DEFAULT_WINDOW_HEIGHT}',
        'window_x': None,
        'window_y': None,
        'theme': 'graphite',
        'font_size': 11,
        'last_directory': '',
        'recent_files': [],
        'platform': 'AVR',
        'sash_positions': {},
        'analysis_width': 320,
        'autosave_enabled': False,
        'autosave_interval': Config.AUTOSAVE_INTERVAL_MS,
        'last_port': 'COM3',
        'offline_mode': False,
        'save_before_build': True,   # FIX36
        'open_files_in_preview': True,
        'default_fqbn': 'esp32:esp32:esp32',
        'serial_baud': '115200',
        'serial_databits': '8',
        'serial_stopbits': '1',
        'serial_parity': 'Brak',
        'serial_flow': 'Brak',
        # Serial monitor settings
        'serial_timeout': '0.5',
        'serial_dtr': True,
        'serial_rts': True,
        'last_serial_port': '',
        'serial_line_ending': '\\r\\n',
        'serial_buffer_size': '5000',
        'serial_word_wrap': True,
        'serial_show_line_numbers': True,
        'serial_auto_log': False,
        'serial_show_nonprintable': True,
        # AI settings
        'openai_api_key': '',
        'openai_model': 'gpt-5.4-mini',
        'openai_default_model_revision': 2,
        'openai_auto_analyze': True,
        'openai_auto_open_tab': True,
        'openai_auto_include_warnings': True,
        'ai_model': 'llama3',
        'ollama_url': 'http://127.0.0.1:11434/api/generate',
        'ollama_model': 'llama3.2',
        'ai_build_mode': 'online',
        'ai_provider': 'ONLINE',
        'ai_chat_memory_limit': 20,
        'ai_chat_save_online': False,   # FIX42: rozmowy ONLINE nie trafiają na dysk
        'ai_chat_save_local': True,
        'ai_chat_retention_days': 30,   # 0 = bez wygasania
        'ai_online_consent': False,     # FIX42: zgoda na wysyłanie kodu do OpenAI
        # Nowe ustawienia dla zaawansowanej walidacji
        'advanced_validation_enabled': True,
        'advanced_validation_auto_run': False,  # Automatycznie po zmianie kodu
        'advanced_validation_check_pins': True,
        'advanced_validation_check_memory': True,
        'advanced_validation_check_isr': True,
        'advanced_validation_check_antipatterns': True,
    }
   
    def __init__(self):
        self.path = Config.SETTINGS_FILE
        self.data = self.DEFAULT.copy()
        self._last_save_ts = 0.0
        self._save_pending = False
        self._save_timer = None
        self._lock = threading.Lock()
        self.load()
       
    def load(self) -> None:
        try:
            self.path.parent.mkdir(exist_ok=True)
            if self.path.exists():
                with open(self.path, 'r', encoding='utf-8') as f:
                    loaded_data = json.load(f)

                    # FIX22: jednorazowa migracja poprzedniego domyślnego modelu.
                    # Jeśli użytkownik miał stary domyślny `gpt-5-mini`, przechodzimy
                    # na `gpt-5.4-mini`. Po migracji flaga pozwala później świadomie
                    # wybrać i zachować `gpt-5-mini` bez ponownego nadpisywania.
                    model_rev = int(loaded_data.get('openai_default_model_revision', 0) or 0)
                    if model_rev < 2:
                        if loaded_data.get('openai_model', 'gpt-5-mini') == 'gpt-5-mini':
                            loaded_data['openai_model'] = 'gpt-5.4-mini'
                        loaded_data['openai_default_model_revision'] = 2

                    # FIX41: nazwy modeli, które nie istnieją w OpenAI (literówki), dają 404.
                    fixed = self.MODEL_FIXES.get(str(loaded_data.get('openai_model', '')).strip().lower())
                    if fixed:
                        logger.info(f"Poprawiono nazwę modelu OpenAI: {loaded_data['openai_model']} -> {fixed}")
                        loaded_data['openai_model'] = fixed

                    self.data.update(loaded_data)
                    logger.info(f"Ustawienia wczytane z {self.path}")
        except json.JSONDecodeError as e:
            logger.error(f"Błąd parsowania ustawień: {e}")
            self.data = self.DEFAULT.copy()
        except PermissionError as e:
            logger.error(f"Brak uprawnień do pliku ustawień: {e}")
        except Exception as e:
            logger.error(f"Nieznany błąd wczytywania ustawień: {e}")

    SAVE_MIN_INTERVAL_S = 1.5

    def save(self, force: bool = False) -> bool:
        """
        Zapis ustawień. Częste wywołania (np. przy zmianie rozmiaru okna)
        są zbijane w jeden zapis – FIX31: zaległy zapis jest teraz zawsze
        dokańczany timerem (wcześniej przepadał), a zapis jest atomowy.
        """
        now = time.time()
        if not force:
            wait = self.SAVE_MIN_INTERVAL_S - (now - self._last_save_ts)
            if wait > 0:
                self._save_pending = True
                if self._save_timer is None:
                    t = threading.Timer(wait, self._flush_pending)
                    t.daemon = True
                    self._save_timer = t
                    t.start()
                return True
        return self._write_now()

    def _flush_pending(self) -> None:
        self._save_timer = None
        if self._save_pending:
            self._write_now()

    def flush(self) -> bool:
        """Natychmiastowy zapis (np. przy zamykaniu aplikacji)."""
        t = self._save_timer
        if t is not None:
            try:
                t.cancel()
            except Exception:
                swallow('config')
            self._save_timer = None
        return self._write_now()

    def _write_now(self) -> bool:
        with self._lock:
            try:
                snapshot = {k: v for k, v in self.data.items() if not k.startswith("_")}
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".json.tmp")
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump(snapshot, f, indent=2, ensure_ascii=False)
                os.replace(tmp, self.path)
                self._last_save_ts = time.time()
                self._save_pending = False
                logger.debug("Ustawienia zapisane")
                return True
            except PermissionError as e:
                logger.error(f"Brak uprawnień do zapisu ustawień: {e}")
                return False
            except Exception as e:
                logger.error(f"Błąd zapisu ustawień: {e}")
                return False

    def get(self, key: str, default: Any = None) -> Any:
        # FIX37: klucze API z magazynu poświadczeń / zmiennej środowiskowej
        from core import secrets
        if secrets.is_secret(key):
            val = secrets.get_secret(key, self.data)
            if self.data.pop("_secrets_migrated", False):
                self.save(force=True)
            return val if val else (default if default is not None else "")
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        from core import secrets
        if secrets.is_secret(key):
            self.last_secret_storage = secrets.set_secret(key, value, self.data)
            return
        self.data[key] = value
       
    def add_recent_file(self, path: str) -> None:
        recent = self.data.get('recent_files', [])
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        self.data['recent_files'] = recent[:Config.MAX_RECENT_FILES]
       
    def clear_recent_files(self) -> None:
        self.data['recent_files'] = []
       
    def autosave_dir(self) -> Path:
        return Config.AUTOSAVE_DIR


# ============================================================================
# KONFIGURACJA MOTYWÓW (bez zmian)
# ============================================================================

