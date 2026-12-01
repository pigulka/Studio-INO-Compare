#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zaawansowana walidacja kodu Arduino

Ten moduł rozszerza podstawową walidację składni (syntax_validator.py)
o reguły specyficzne dla platformy Arduino, analizę pamięci,
wykrywanie antywzorców i potencjalnych problemów z wydajnością.

Główne funkcje:
- Sprawdzanie poprawności użycia pinów
- Analiza wykorzystania pamięci RAM/Flash
- Wykrywanie problemów w przerwaniach (ISR)
- Walidacja przepływu sterowania
- Wykrywanie antywzorców i potencjalnych błędów
- Sprawdzanie zależności bibliotek
"""

import re
from typing import List, Set, Dict, Tuple, Any

# Importujemy własne klasy
from models.dataclasses import ValidationError
from analyzers.code_analyzer import CodeAnalyzer


class AdvancedValidator:
    """
    Zaawansowany walidator kodu Arduino.
    
    Używa CodeAnalyzer do uzyskania szczegółowych informacji o strukturze kodu,
    a następnie stosuje szereg reguł walidacyjnych specyficznych dla Arduino.
    
    Atrybuty:
        errors: Lista błędów (krytyczne problemy)
        warnings: Lista ostrzeżeń (potencjalne problemy)
        analyzer: Instancja CodeAnalyzer do analizy kodu
        platform: Aktualna platforma ('AVR', 'ESP32', itp.)
    """
    
    # Stałe dla progów ostrzeżeń
    RAM_WARNING_THRESHOLD = 0.8  # 80% użycia RAM -> ostrzeżenie
    STACK_LOCAL_ARRAY_LIMIT = 256  # Bajty - duża tablica lokalna
    STRING_USAGE_WARNING = True   # Ostrzegaj o użyciu String
    
    # Mapowanie platform na maksymalny rozmiar stosu (w bajtach)
    PLATFORM_STACK_LIMITS = {
        'AVR': 512,        # Arduino UNO/Nano
        'AVR_MEGA': 1024,  # Arduino Mega
        'ESP8266': 4096,   # ESP8266
        'ESP32': 8192,     # ESP32
    }
    
    def __init__(self):
        """Inicjalizacja walidatora"""
        self.errors: List[ValidationError] = []
        self.warnings: List[ValidationError] = []
        self.analyzer = CodeAnalyzer()
        self.platform = 'AVR'  # Domyślna platforma
        
    def validate(self, code: str, platform: str = 'AVR') -> bool:
        """
        Główna metoda walidacji - wykonuje wszystkie sprawdzenia.
        
        Args:
            code: Kod źródłowy do analizy
            platform: Platforma docelowa ('AVR', 'ESP32', itp.)
            
        Returns:
            True jeśli kod jest poprawny (brak błędów), False w przeciwnym razie
        """
        # Resetuj stan
        self.errors = []
        self.warnings = []
        self.platform = platform
        
        # Wykonaj pełną analizę kodu
        self.analyzer.platform = platform
        self.analyzer.analyze(code)
        
        # Wykonaj wszystkie grupy sprawdzeń
        self._check_arduino_specific()      # Sprawdzenia Arduino
        self._check_memory_issues()         # Problemy z pamięcią
        self._check_control_flow(code)      # Przepływ sterowania
        self._check_antipatterns(code)      # Antywzorce
        self._check_dependencies()          # Zależności bibliotek
        self._check_isr_safety()            # Bezpieczeństwo przerwań
        self._check_power_optimization()    # Optymalizacja energetyczna
        
        # Walidacja zakończona - zwróć czy nie ma błędów
        return len(self.errors) == 0
    
    # ======================================================================
    # SEKCJA 1: Sprawdzenia specyficzne dla Arduino
    # ======================================================================
    
    def _check_arduino_specific(self) -> None:
        """
        Sprawdzenia charakterystyczne dla platformy Arduino.
        
        Obejmuje:
        - Inicjalizację pinów przed użyciem
        - Konflikty trybów pinów
        - Poprawność wartości pinów dla platformy
        - Użycie wbudowanych funkcji Arduino
        """
        self._check_pin_initialization()
        self._check_pin_conflicts()
        self._check_pin_values()
        self._check_arduino_functions()
    
    def _check_pin_initialization(self) -> None:
        """
        Sprawdza czy wszystkie używane piny mają wcześniejsze pinMode().
        
        Częsty błąd: digitalWrite(pin, HIGH) bez wcześniejszego ustawienia trybu.
        """
        pins_used: Set[str] = set()        # Piny używane do odczytu/zapisu
        pins_initialized: Set[str] = set()  # Piny z pinMode()
        
        # Zbierz informacje o pinach z analyzer
        for pin in self.analyzer.pins:
            if pin.usage == 'pinMode':
                pins_initialized.add(pin.pin_number)
            else:
                pins_used.add(pin.pin_number)
        
        # Znajdź piny użyte bez inicjalizacji
        uninitialized = pins_used - pins_initialized
        
        for pin in sorted(uninitialized):
            # Znajdź linię gdzie pin jest użyty (dla lepszego komunikatu)
            line_num = 0
            for p in self.analyzer.pins:
                if p.pin_number == pin and p.usage != 'pinMode':
                    line_num = p.line
                    break
            
            self.warnings.append(ValidationError(
                line_num,
                f"Pin {pin} jest używany bez wcześniejszego ustawienia trybu (pinMode)",
                "warning"
            ))
    
    def _check_pin_conflicts(self) -> None:
        """Wykrywa sprzeczne deklaracje ``pinMode()`` dla tego samego pinu.

        Operacje takie jak ``digitalWrite()`` i ``digitalRead()`` opisują sposób
        użycia pinu, a nie zmianę jego trybu. Wcześniej były porównywane z
        ``OUTPUT/INPUT`` i generowały fałszywe konflikty.
        """
        pin_modes: Dict[str, Tuple[str, int]] = {}  # pin -> (tryb pinMode, linia)

        for pin in self.analyzer.pins:
            if pin.usage != 'pinMode':
                continue

            current_mode = (pin.mode or '').strip()
            if pin.pin_number in pin_modes:
                prev_mode, prev_line = pin_modes[pin.pin_number]
                if prev_mode and current_mode and prev_mode != current_mode:
                    self.warnings.append(ValidationError(
                        pin.line,
                        f"Pin {pin.pin_number} ma sprzeczne pinMode: '{current_mode}' "
                        f"po wcześniejszym '{prev_mode}' (linia {prev_line})",
                        "warning"
                    ))
            else:
                pin_modes[pin.pin_number] = (current_mode, pin.line)
    
    def _check_pin_values(self) -> None:
        """
        Sprawdza czy numery pinów są poprawne dla danej platformy.
        
        Dla różnych płytek dostępne są różne zakresy pinów.
        """
        # Definicje dostępnych pinów dla różnych platform
        platform_pins = {
            'AVR': {
                'digital': list(range(0, 14)) + list(range(14, 20)),  # A0-A5 to 14-19
                'analog': list(range(14, 20)),  # A0-A5
                'pwm': [3, 5, 6, 9, 10, 11]     # Piny z PWM na UNO
            },
            'AVR_MEGA': {
                'digital': list(range(0, 54)),
                'analog': list(range(54, 70)),  # A0-A15
                'pwm': list(range(2, 14)) + [44, 45, 46]
            },
            'ESP32': {
                'digital': list(range(0, 40)),
                'analog': [32, 33, 34, 35, 36, 37, 38, 39],
                'pwm': list(range(0, 40))  # Większość pinów może być PWM
            },
            'ESP8266': {
                'digital': [0, 1, 2, 3, 4, 5, 12, 13, 14, 15, 16],
                'analog': [17],  # A0
                'pwm': [0, 1, 2, 3, 4, 5, 12, 13, 14, 15]
            }
        }
        
        # Pobierz dostępne piny dla bieżącej platformy
        pins_info = platform_pins.get(self.platform, platform_pins['AVR'])
        valid_digital = pins_info['digital']
        valid_analog = pins_info['analog']
        valid_pwm = pins_info['pwm']
        
        for pin_info in self.analyzer.pins:
            pin_num = pin_info.pin_number
            
            # Sprawdź czy pin jest numeryczny (nie stała)
            if pin_num.isdigit():
                pin_int = int(pin_num)
                
                # Sprawdź dla różnych typów użycia
                if pin_info.mode == 'DIGITAL' and pin_int not in valid_digital:
                    self.warnings.append(ValidationError(
                        pin_info.line,
                        f"Pin {pin_num} nie jest cyfrowy na platformie {self.platform}",
                        "warning"
                    ))
                elif pin_info.mode == 'ANALOG' and pin_int not in valid_analog:
                    self.warnings.append(ValidationError(
                        pin_info.line,
                        f"Pin {pin_num} nie jest analogowy na platformie {self.platform}",
                        "warning"
                    ))
                elif pin_info.usage == 'analogWrite' and pin_int not in valid_pwm:
                    self.warnings.append(ValidationError(
                        pin_info.line,
                        f"Pin {pin_num} nie obsługuje PWM (analogWrite) na platformie {self.platform}",
                        "warning"
                    ))
    
    def _check_arduino_functions(self) -> None:
        """
        Sprawdza poprawne użycie wbudowanych funkcji Arduino.
        """
        # Słownik funkcji i wymaganych parametrów
        function_checks = {
            'pinMode': {
                'params': 2,
                'param_types': ['pin', 'mode'],
                'valid_modes': ['INPUT', 'OUTPUT', 'INPUT_PULLUP']
            },
            'digitalWrite': {
                'params': 2,
                'param_types': ['pin', 'value'],
                'valid_values': ['HIGH', 'LOW']
            },
            'analogWrite': {
                'params': 2,
                'param_types': ['pin', 'value'],
                'value_range': (0, 255)
            },
            'analogRead': {
                'params': 1,
                'param_types': ['pin']
            },
            'delay': {
                'params': 1,
                'param_types': ['ms'],
                'min_value': 0
            },
            'delayMicroseconds': {
                'params': 1,
                'param_types': ['us'],
                'min_value': 0,
                'max_value': 16383  # Maksymalna wartość dla 16-bit timera
            }
        }
        
        # Przeanalizuj kod linia po linii
        lines = self.analyzer._code.split('\n') if hasattr(self.analyzer, '_code') else []
        
        for i, line in enumerate(lines, 1):
            for func_name, rules in function_checks.items():
                # Znajdź wywołania funkcji
                pattern = rf'{func_name}\s*\(([^)]*)\)'
                matches = re.finditer(pattern, line)
                
                for match in matches:
                    params_str = match.group(1).strip()
                    params = [p.strip() for p in params_str.split(',') if p.strip()]
                    
                    # Sprawdź liczbę parametrów
                    if len(params) != rules['params']:
                        self.errors.append(ValidationError(
                            i,
                            f"{func_name}() wymaga {rules['params']} parametrów, "
                            f"podano {len(params)}",
                            "error"
                        ))
                        continue
                    
                    # Specyficzne sprawdzenia dla poszczególnych funkcji
                    if func_name == 'pinMode' and len(params) >= 2:
                        mode = params[1]
                        if mode not in rules['valid_modes']:
                            self.errors.append(ValidationError(
                                i,
                                f"Nieprawidłowy tryb pinMode: '{mode}'. "
                                f"Dozwolone: {', '.join(rules['valid_modes'])}",
                                "error"
                            ))
                    
                    elif func_name == 'digitalWrite' and len(params) >= 2:
                        value = params[1]
                        if value not in rules['valid_values']:
                            self.warnings.append(ValidationError(
                                i,
                                f"digitalWrite() wartość '{value}' - czy na pewno? "
                                f"Zwykle używa się HIGH/LOW",
                                "warning"
                            ))
    
    # ======================================================================
    # SEKCJA 2: Analiza pamięci
    # ======================================================================
    
    def _check_memory_issues(self) -> None:
        """
        Kompleksowa analiza wykorzystania pamięci.
        
        Sprawdza:
        - Przekroczenie limitów RAM
        - Ryzyko przepełnienia stosu
        - Fragmentację pamięci
        - Efektywność wykorzystania pamięci
        """
        if not self.analyzer.memory:
            return
        
        self._check_ram_usage()
        self._check_stack_overflow_risk()
        self._check_flash_usage()
        self._check_memory_fragmentation()
    
    def _check_ram_usage(self) -> None:
        """
        Sprawdza wykorzystanie RAM i ostrzega przed przekroczeniem limitów.
        """
        mem = self.analyzer.memory
        ram_ratio = mem.used_ram / mem.total_ram if mem.total_ram > 0 else 0
        
        # Ostrzeżenie przy wysokim użyciu RAM
        if ram_ratio > self.RAM_WARNING_THRESHOLD:
            self.warnings.append(ValidationError(
                0,
                f"Wysokie użycie RAM: {mem.used_ram}/{mem.total_ram}B "
                f"({ram_ratio*100:.1f}%) - ryzyko niestabilności",
                "warning"
            ))
        
        # Błąd przy przekroczeniu RAM
        if mem.used_ram > mem.total_ram:
            self.errors.append(ValidationError(
                0,
                f"PRZEKROCZONO RAM! Potrzebne: {mem.used_ram}B, "
                f"Dostępne: {mem.total_ram}B",
                "error"
            ))
    
    def _check_stack_overflow_risk(self) -> None:
        """
        Analizuje ryzyko przepełnienia stosu.
        
        Stack overflow to częsty problem na małych mikrokontrolerach.
        """
        # 1. Duże tablice lokalne (alokowane na stosie)
        for arr in self.analyzer.arrays:
            if arr.scope != 'global' and arr.size_bytes > self.STACK_LOCAL_ARRAY_LIMIT:
                self.warnings.append(ValidationError(
                    arr.line,
                    f"Duża tablica lokalna '{arr.name}' ({arr.size_bytes}B) - "
                    f"alokowana na stosie, ryzyko przepełnienia",
                    "warning"
                ))
        
        # 2. Głęboka rekurencja
        recursive_funcs = self._find_recursive_functions()
        for func_name, line in recursive_funcs:
            self.warnings.append(ValidationError(
                line,
                f"Funkcja '{func_name}' jest rekurencyjna. "
                f"Na AVR/ESP rekurencja jest niebezpieczna (ograniczony stos)",
                "warning"
            ))
        
        # 3. Duża liczba zmiennych lokalnych w jednej funkcji
        local_vars_by_func: Dict[str, int] = {}
        for var in self.analyzer.local_vars:
            if var.scope not in local_vars_by_func:
                local_vars_by_func[var.scope] = 0
            local_vars_by_func[var.scope] += var.size_bytes
        
        for func_name, total_size in local_vars_by_func.items():
            stack_limit = self.PLATFORM_STACK_LIMITS.get(self.platform, 512)
            if total_size > stack_limit * 0.5:  # >50% stosu w jednej funkcji
                self.warnings.append(ValidationError(
                    0,
                    f"Funkcja '{func_name}' używa {total_size}B zmiennych lokalnych "
                    f"- może to stanowić >50% dostępnego stosu",
                    "warning"
                ))
    
    def _find_recursive_functions(self) -> List[Tuple[str, int]]:
        """
        Wykrywa funkcje rekurencyjne (wywołujące samych siebie).
        
        Returns:
            Lista krotek (nazwa_funkcji, numer_linii)
        """
        recursive = []
        
        for func in self.analyzer.functions:
            # FunctionInfo.body zawiera również deklarację, np.
            # ``void setup() { ... }``. Szukanie w całym body powodowało więc,
            # że każda funkcja wyglądała jak rekurencyjna. Analizujemy wyłącznie
            # zawartość po pierwszym nawiasie klamrowym.
            body = func.body or ''
            brace = body.find('{')
            executable_body = body[brace + 1:] if brace >= 0 else body
            pattern = rf'\b{re.escape(func.name)}\s*\('
            if re.search(pattern, executable_body):
                recursive.append((func.name, func.start_line))
        
        return recursive
    
    def _check_flash_usage(self) -> None:
        """
        Sprawdza wykorzystanie pamięci Flash (programu).
        """
        if not self.analyzer.memory:
            return
        
        mem = self.analyzer.memory
        flash_ratio = mem.used_flash / mem.total_flash if mem.total_flash > 0 else 0
        
        if flash_ratio > 0.9:
            self.warnings.append(ValidationError(
                0,
                f"Bardzo wysokie użycie Flash: {flash_ratio*100:.1f}%. "
                f"Rozważ optymalizację kodu",
                "warning"
            ))
        
        if mem.used_flash > mem.total_flash:
            self.errors.append(ValidationError(
                0,
                "PRZEKROCZONO Flash! Kod za duży dla tej płytki",
                "error"
            ))
    
    def _check_memory_fragmentation(self) -> None:
        """
        Wykrywa potencjalne źródła fragmentacji pamięci.
        
        Głównym winowajcą jest klasa String, która dynamicznie alokuje pamięć.
        """
        for var in self.analyzer.global_vars + self.analyzer.local_vars:
            if var.var_type == "String":
                # Sprawdź czy String jest modyfikowany (np. przez +=)
                if var.scope == "global":
                    self.warnings.append(ValidationError(
                        var.line,
                        f"Globalny obiekt String '{var.name}' - "
                        f"może powodować fragmentację pamięci",
                        "warning"
                    ))
                
                # Sprawdź czy String jest używany w przerwaniach
                for func in self.analyzer.functions:
                    if func.name.startswith("ISR") and var.name in func.body:
                        self.errors.append(ValidationError(
                            func.start_line,
                            f"Użycie String '{var.name}' w przerwaniu - "
                            f"NIEBEZPIECZNE! (może powodować niewyjaśnione błędy)",
                            "error"
                        ))
    
    # ======================================================================
    # SEKCJA 3: Analiza przepływu sterowania
    # ======================================================================
    
    def _check_control_flow(self, code: str) -> None:
        """
        Analizuje przepływ sterowania w poszukiwaniu potencjalnych problemów.
        """
        self._check_infinite_loops()
        self._check_unreachable_code(code)
        self._check_missing_returns()
        self._check_switch_statements(code)
    
    def _check_infinite_loops(self) -> None:
        """
        Sprawdza czy loop() zawiera delay() lub inne mechanizmy zapobiegające
        blokowaniu systemu.
        """
        if not self.analyzer.loop_func:
            return
        
        body = self.analyzer.loop_func.body
        
        # Sprawdź obecność delay lub yield
        has_delay = 'delay(' in body
        has_yield = 'yield' in body
        
        if not has_delay and not has_yield:
            # Sprawdź czy nie ma pętli while(1) bez wyjścia
            if 'while(1)' in body or 'while(true)' in body:
                # Ale jeśli to jedyna pętla w loop, to OK
                pass
            else:
                self.warnings.append(ValidationError(
                    self.analyzer.loop_func.start_line,
                    "loop() nie zawiera delay() - może blokować inne zadania "
                    "(watchdog, przerwania, Serial)",
                    "warning"
                ))
    
    def _check_unreachable_code(self, code: str) -> None:
        """
        Wykrywa kod, który nigdy nie zostanie wykonany.
        """
        lines = code.split('\n')
        
        for i, line in enumerate(lines, 1):
            # Kod po return (wewnątrz funkcji)
            if 'return;' in line or 'return ' in line:
                # Sprawdź następne linie aż do zamknięcia bloku
                j = i
                brace_count = line.count('{') - line.count('}')
                
                while j < len(lines) and brace_count > 0:
                    j += 1
                    if j >= len(lines):
                        break
                    brace_count += lines[j-1].count('{') - lines[j-1].count('}')
                    
                    # Jeśli jest kod między return a zamknięciem
                    next_line = lines[j-1].strip()
                    if next_line and not next_line.startswith('}'):
                        self.warnings.append(ValidationError(
                            j,
                            f"Kod po linii {i} (return) nie zostanie wykonany",
                            "warning"
                        ))
                        break
    
    def _check_missing_returns(self) -> None:
        """
        Sprawdza czy funkcje zwracające wartość mają return we wszystkich ścieżkach.
        """
        non_void_funcs = [f for f in self.analyzer.functions 
                         if f.return_type not in ['void', '']]
        
        for func in non_void_funcs:
            body = func.body
            
            # Znajdź wszystkie return w funkcji
            returns = re.findall(r'\breturn\b', body)
            
            if not returns:
                self.errors.append(ValidationError(
                    func.start_line,
                    f"Funkcja '{func.name}' zwraca {func.return_type} "
                    f"ale nie zawiera return",
                    "error"
                ))
                continue
            
            # Sprawdź czy ostatnia instrukcja to return (jeśli nie ma '}')
            last_line = body.strip().split('\n')[-1].strip()
            if last_line != '}' and 'return' not in last_line:
                self.warnings.append(ValidationError(
                    func.end_line - 1,
                    f"Funkcja '{func.name}' może nie mieć return w każdej ścieżce",
                    "warning"
                ))
    
    def _check_switch_statements(self, code: str) -> None:
        """
        Sprawdza poprawność instrukcji switch.
        """
        lines = code.split('\n')
        
        in_switch = False
        switch_line = 0
        has_default = False
        
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            
            if 'switch(' in stripped or 'switch (' in stripped:
                in_switch = True
                switch_line = i
                has_default = False
            
            if in_switch:
                if 'break;' in stripped:
                    pass  # OK
                if 'default:' in stripped:
                    has_default = True
                
                # Koniec switch'a
                if stripped == '}':
                    if not has_default:
                        self.warnings.append(ValidationError(
                            switch_line,
                            "Switch bez 'default:' - może pomijać niektóre przypadki",
                            "warning"
                        ))
                    in_switch = False
    
    # ======================================================================
    # SEKCJA 4: Antywzorce i potencjalne błędy
    # ======================================================================
    
    def _check_antipatterns(self, code: str) -> None:
        """
        Wykrywa znane antywzorce w kodzie Arduino.
        """
        lines = code.split('\n')
        
        # Definicje antywzorców: (wzorzec, komunikat, typ, funkcja naprawcza)
        antipatterns = [
            # Magic numbers
            (r'pinMode\(\s*(\d+)\s*,', 
             "Użyto bezpośredniego numeru pinu {} zamiast stałej",
             "warning",
             "Zdefiniuj stałą: #define LED_PIN {}"),
            
            # Brak obsługi Serial.available
            (r'Serial\.read\(\)',
             "Serial.read() bez sprawdzenia Serial.available()",
             "warning",
             "Użyj: if (Serial.available()) { ... }"),
            
            # Puste pętle
            (r'for\s*\([^;]*;[^;]*;[^)]*\)\s*;',
             "Pusta pętla for",
             "warning",
             "Jeśli celowe, dodaj komentarz // oczekiwanie"),
            
            # while(1) bez wyjścia
            (r'while\s*\(\s*1\s*\)\s*{',
             "while(1) bez możliwości wyjścia - może zablokować system",
             "warning",
             "Rozważ dodanie warunku lub delay()"),
            
            # Użycie float na AVR (kosztowne)
            (r'\bfloat\b',
             "Użycie float na AVR - kosztowne obliczeniowo",
             "warning",
             "Rozważ użycie int lub fixed-point"),
            
            # Opóźnienia > 10s w delay()
            (r'delay\(\s*(\d{5,})\s*\)',
             "Bardzo długie delay({}) - blokuje system na {}s",
             "warning",
             "Rozważ użycie millis() i state machine"),
        ]
        
        for i, line in enumerate(lines, 1):
            for pattern, msg_template, severity, suggestion in antipatterns:
                match = re.search(pattern, line)
                if match:
                    # Sformatuj komunikat
                    if match.groups():
                        msg = msg_template.format(*match.groups())
                    else:
                        msg = msg_template
                    
                    # Dodaj sugestię
                    full_msg = f"{msg}\n  Sugestia: {suggestion.format(*match.groups()) if match.groups() else suggestion}"
                    
                    if severity == "error":
                        self.errors.append(ValidationError(i, full_msg, "error"))
                    else:
                        self.warnings.append(ValidationError(i, full_msg, "warning"))
    
    # ======================================================================
    # SEKCJA 5: Bezpieczeństwo przerwań (ISR)
    # ======================================================================
    
    def _check_isr_safety(self) -> None:
        """
        Sprawdza bezpieczeństwo procedur obsługi przerwań (ISR).
        
        ISR muszą być krótkie i nie używać pewnych funkcji.
        """
        isr_functions = []
        
        # Znajdź funkcje ISR
        for func in self.analyzer.functions:
            if func.name.startswith("ISR") or "__vector" in func.name:
                isr_functions.append(func)
        
        if not isr_functions:
            return
        
        # Lista funkcji niebezpiecznych w ISR
        unsafe_in_isr = [
            'delay', 'Serial.print', 'Serial.println', 
            'malloc', 'free', 'new', 'delete',
            'millis', 'micros',  # mogą być safe, ale zależą od implementacji
        ]
        
        for isr in isr_functions:
            body = isr.body
            
            # Sprawdź długość ISR
            line_count = len(body.split('\n'))
            if line_count > 20:
                self.warnings.append(ValidationError(
                    isr.start_line,
                    f"ISR '{isr.name}' jest długa ({line_count} linii) - "
                    f"może blokować inne przerwania",
                    "warning"
                ))
            
            # Sprawdź niebezpieczne funkcje
            for unsafe in unsafe_in_isr:
                if unsafe in body:
                    self.errors.append(ValidationError(
                        isr.start_line,
                        f"ISR '{isr.name}' używa '{unsafe}' - NIEBEZPIECZNE! "
                        f"ISR powinny być szybkie i nie używać tych funkcji",
                        "error"
                    ))
            
            # Sprawdź pętle bez wyjścia
            if 'while(1)' in body or 'while(true)' in body:
                self.errors.append(ValidationError(
                    isr.start_line,
                    f"ISR '{isr.name}' zawiera nieskończoną pętlę - "
                    f"zablokuje system",
                    "error"
                ))
    
    # ======================================================================
    # SEKCJA 6: Zależności i biblioteki
    # ======================================================================
    
    def _check_dependencies(self) -> None:
        """
        Sprawdza zależności od bibliotek zewnętrznych.
        
        Wykrywa potencjalne problemy z brakującymi bibliotekami
        i konfliktami wersji.
        """
        # Lista popularnych bibliotek i ich wzajemnych konfliktów
        library_conflicts = {
            'SoftwareSerial': ['AltSoftSerial', 'NeoSWSerial'],
            'ESP8266WiFi': ['WiFi'],  # na ESP8266
            'WiFi': ['ESP8266WiFi'],  # na ESP32
        }
        
        # Zbierz wszystkie includy
        included_libs = [lib.name for lib in self.analyzer.libraries]
        
        # Sprawdź konflikty
        for lib1, conflicts in library_conflicts.items():
            if lib1 in included_libs:
                for lib2 in conflicts:
                    if lib2 in included_libs:
                        # Znajdź linię gdzie występuje konflikt
                        line_num = 0
                        for lib in self.analyzer.libraries:
                            if lib.name == lib2:
                                line_num = lib.line
                                break
                        
                        self.warnings.append(ValidationError(
                            line_num,
                            f"Biblioteka '{lib2}' może konfliktować z '{lib1}'. "
                            f"Sprawdź dokumentację.",
                            "warning"
                        ))
        
        # Sprawdź czy używane funkcje wymagają konkretnych bibliotek
        # (to wymagałoby zaawansowanej analizy - na razie pomijamy)
    
    # ======================================================================
    # SEKCJA 7: Optymalizacja energetyczna
    # ======================================================================
    
    def _check_power_optimization(self) -> None:
        """
        Sprawdza możliwości optymalizacji poboru energii.
        Przydatne przy projektach bateryjnych.
        """
        if self.platform not in ['AVR', 'ESP32']:
            return
        
        # Sprawdź czy kod korzysta z trybów uśpienia
        has_sleep = False
        sleep_funcs = ['sleep_enable', 'sleep_mode', 'esp_deep_sleep', 'esp_light_sleep']
        
        for func in self.analyzer.functions:
            for sleep_func in sleep_funcs:
                if sleep_func in func.body:
                    has_sleep = True
                    break
        
        if not has_sleep and self.analyzer.loop_func:
            # To nie jest błąd, ale może być sugestia dla projektów bateryjnych
            pass  # Na razie pomijamy ostrzeżenie
    
    # ======================================================================
    # SEKCJA 8: Metody pomocnicze
    # ======================================================================
    
    def get_summary(self) -> Dict[str, Any]:
        """
        Zwraca podsumowanie walidacji.
        
        Returns:
            Słownik z liczbą błędów, ostrzeżeń i listami
        """
        return {
            'errors_count': len(self.errors),
            'warnings_count': len(self.warnings),
            'errors': [(e.line, e.message) for e in self.errors],
            'warnings': [(w.line, w.message) for w in self.warnings],
            'valid': len(self.errors) == 0
        }
    
    def print_report(self) -> str:
        """
        Generuje czytelny raport z walidacji.
        
        Returns:
            Sformatowany string z raportem
        """
        lines = []
        lines.append("=" * 60)
        lines.append("📊 RAPORT ZAAWANSOWANEJ WALIDACJI")
        lines.append("=" * 60)
        
        if not self.errors and not self.warnings:
            lines.append("✅ Kod nie zawiera błędów ani ostrzeżeń!")
            return "\n".join(lines)
        
        if self.errors:
            lines.append(f"\n❌ BŁĘDY ({len(self.errors)}):")
            for err in self.errors:
                lines.append(f"  Linia {err.line}: {err.message}")
        
        if self.warnings:
            lines.append(f"\n⚠️ OSTRZEŻENIA ({len(self.warnings)}):")
            for warn in self.warnings:
                lines.append(f"  Linia {warn.line}: {warn.message}")
        
        lines.append("\n" + "=" * 60)
        return "\n".join(lines)


# ======================================================================
# PRZYKŁAD UŻYCIA
# ======================================================================

if __name__ == "__main__":
    """
    Przykład demonstrujący działanie AdvancedValidator.
    Uruchom ten plik bezpośrednio, aby zobaczyć walidację przykładowego kodu.
    """
    
    # Przykładowy kod z różnymi problemami
    sample_code = """
// Złe praktyki - kod do analizy
#define LED 13
#define SENSOR A0

int global_counter = 0;
String buffer = "";  // Potencjalna fragmentacja

void setup() {
    pinMode(LED, OUTPUT);
    Serial.begin(9600);
    
    int local_array[100];  // Duża tablica lokalna
    for(int i=0; i<100; i++) {
        local_array[i] = i;
    }
}

void loop() {
    // Brak delay - może blokować
    
    digitalWrite(13, HIGH);  // Pin bez pinMode? (ale LED zdefiniowane)
    
    if (Serial.read()) {  // Brak sprawdzenia available
        buffer += Serial.read();  // String w loop
    }
    
    delay(10000);  // Bardzo długi delay
}

// Funkcja zwracająca wartość bez return
int bad_function() {
    int x = 10;
    // Brak return!
}

// Rekurencja - niebezpieczna
void recursive() {
    recursive();
}

// ISR z niebezpiecznymi funkcjami
ISR(TIMER1_OVF_vect) {
    delay(10);  // ZABRONIONE!
    Serial.println("test");  // ZABRONIONE!
}

// Switch bez default
void test_switch(int x) {
    switch(x) {
        case 1:
            break;
        case 2:
            break;
    }
}
"""
    
    print("=" * 70)
    print("🔍 URUCHOMIENIE ZAAWANSOWANEJ WALIDACJI")
    print("=" * 70)
    
    # Utwórz walidator
    validator = AdvancedValidator()
    
    # Wykonaj walidację
    is_valid = validator.validate(sample_code, platform='AVR')
    
    # Wyświetl raport
    print(validator.print_report())
    
    # Szczegółowe statystyki
    summary = validator.get_summary()
    print("\n📈 Podsumowanie:")
    print(f"  - Błędy: {summary['errors_count']}")
    print(f"  - Ostrzeżenia: {summary['warnings_count']}")
    print(f"  - Kod poprawny: {'TAK' if summary['valid'] else 'NIE'}")