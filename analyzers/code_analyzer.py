#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – analyzers.code_analyzer."""

from core.safe import swallow
import re
from typing import Dict, List, Optional, Set, Any

from core.constants import TYPE_SIZES, MEMORY


from models.dataclasses import LibraryInfo, FunctionInfo, VariableInfo, PinInfo, DefineInfo, StructInfo, ArrayInfo, MemoryInfo

class CodeAnalyzer:
    def __init__(self, platform: str = 'AVR'):
        self.platform = platform
        self.reset()
       
    def reset(self) -> None:
        self.functions: List[FunctionInfo] = []
        self.global_vars: List[VariableInfo] = []
        self.local_vars: List[VariableInfo] = []
        self.pins: List[PinInfo] = []
        self.defines: List[DefineInfo] = []
        self.structs: List[StructInfo] = []
        self.arrays: List[ArrayInfo] = []
        self.libraries: List[LibraryInfo] = []
        self.project_files: List[Dict[str, Any]] = []
        self.pin_numbers: Set[str] = set()
        self.setup_func: Optional[FunctionInfo] = None
        self.loop_func: Optional[FunctionInfo] = None
        self.memory: Optional[MemoryInfo] = None
       
    def type_size(self, t: str) -> int:
        t = re.sub(r'(const|static|volatile|unsigned|signed)\s*', '', t).strip()
        return TYPE_SIZES.get(self.platform, TYPE_SIZES['AVR']).get(t, 2)
       
    def analyze(self, code: str) -> None:
        self.reset()
        lines = code.split('\n')
       
        self._find_includes(lines)
        self._find_defines(lines)
        self._find_structs(code)
        self._find_functions(code)
        self._find_variables(code, lines)
        self._find_pins(lines)
        self._find_arrays(lines)
        self._calc_memory()
       
    def _find_includes(self, lines: List[str]) -> None:
        for i, line in enumerate(lines, 1):
            m = re.search(r'#include\s*([<"])([^>"]+)[>"]', line)
            if m:
                is_local = m.group(1) == '"'
                self.libraries.append(LibraryInfo(m.group(2), i, is_local))
                if is_local:
                    self.project_files.append({'name': m.group(2), 'line': i})
                   
    def _find_defines(self, lines: List[str]) -> None:
        for i, line in enumerate(lines, 1):
            m = re.match(r'#define\s+(\w+)\s+(.+)', line.strip())
            if m:
                self.defines.append(DefineInfo(m.group(1), m.group(2).strip(), i))
                if re.match(r'\d+$', m.group(2).strip()):
                    self.pin_numbers.add(m.group(2).strip())
                   
    def _find_structs(self, code: str) -> None:
        for m in re.finditer(r'struct\s+(\w+)\s*\{([^}]*)\}', code, re.DOTALL):
            start = code[:m.start()].count('\n') + 1
            end = code[:m.end()].count('\n') + 1
            members = re.findall(r'(\w+)\s+(\w+)', m.group(2))
            size = sum(self.type_size(t) for t, _ in members)
            self.structs.append(StructInfo(m.group(1), members, start, end, size))
           
    def _find_functions(self, code: str) -> None:
        pattern = re.compile(
            r'^[ \t]*((?:static\s+)?(?:inline\s+)?'
            r'(?:void|int|long|float|double|char|byte|bool|boolean|'
            r'String|uint\d+_t|int\d+_t|unsigned\s+\w+|\w+))'
            r'\s+(\w+)\s*\(([^)]*)\)\s*\{', re.MULTILINE)
           
        for m in pattern.finditer(code):
            start = code[:m.start()].count('\n') + 1
            brace = 1
            pos = m.end()
            while brace > 0 and pos < len(code):
                if code[pos] == '{':
                    brace += 1
                elif code[pos] == '}':
                    brace -= 1
                pos += 1
            end = code[:pos].count('\n') + 1
            body = code[m.start():pos]
           
            func = FunctionInfo(m.group(2), m.group(1).strip(), m.group(3).strip(),
                               start, end, body)
            self.functions.append(func)
           
            if func.name == 'setup':
                self.setup_func = func
            elif func.name == 'loop':
                self.loop_func = func
               
            self._find_local_vars(body, func.name, start)
           
    def _find_variables(self, code: str, lines: List[str]) -> None:
        pattern = re.compile(
            r'^[ \t]*((?:const\s+)?(?:static\s+)?(?:volatile\s+)?'
            r'(?:int|long|float|double|char|byte|bool|boolean|String|'
            r'uint\d+_t|int\d+_t|unsigned\s+\w+))\s+(\w+)\s*(?:=\s*([^;]+))?;',
            re.MULTILINE)
           
        func_ranges = [(f.start_line, f.end_line) for f in self.functions]
        struct_ranges = [(s.start_line, s.end_line) for s in self.structs]
       
        for i, line in enumerate(lines, 1):
            if any(s <= i <= e for s, e in func_ranges + struct_ranges):
                continue
            if line.strip().startswith('//') or '[' in line:
                continue
            m = pattern.match(line)
            if m:
                t = m.group(1).strip()
                self.global_vars.append(VariableInfo(
                    m.group(2), t, m.group(3).strip() if m.group(3) else '',
                    i, 'global', self.type_size(t)))
                   
    def _find_local_vars(self, body: str, func: str, start: int) -> None:
        pattern = re.compile(
            r'(int|long|float|double|char|byte|bool|boolean|String|'
            r'uint\d+_t|int\d+_t)\s+(\w+)\s*(?:=\s*([^;,]+))?[;,]')
           
        for i, line in enumerate(body.split('\n')):
            if i == 0:
                continue
            for m in pattern.finditer(line):
                if '[' not in m.group(2):
                    t = m.group(1)
                    self.local_vars.append(VariableInfo(
                        m.group(2), t, m.group(3).strip() if m.group(3) else '',
                        start + i, func, self.type_size(t)))
                       
    def _find_pins(self, lines: List[str]) -> None:
        patterns = [
            (r'pinMode\s*\(\s*(\w+)\s*,\s*(INPUT|OUTPUT|INPUT_PULLUP)\s*\)', 'MODE'),
            (r'(digitalWrite|digitalRead)\s*\(\s*(\w+)', 'DIGITAL'),
            (r'(analogWrite|analogRead)\s*\(\s*(\w+)', 'ANALOG'),
        ]
       
        func_map = {(f.start_line, f.end_line): f.name for f in self.functions}
       
        def get_ctx(ln: int) -> str:
            for (s, e), n in func_map.items():
                if s <= ln <= e:
                    return n
            return 'global'
           
        for i, line in enumerate(lines, 1):
            ctx = get_ctx(i)
            for pat, ptype in patterns:
                for m in re.finditer(pat, line):
                    if ptype == 'MODE':
                        pin, mode, usage = m.group(1), m.group(2), 'pinMode'
                    else:
                        usage, pin = m.group(1), m.group(2)
                        mode = ptype
                   
                    pin_name = pin
                    for d in self.defines:
                        if d.name == pin:
                            pin_name = f"{pin} ({d.value})"
                            break
                           
                    self.pins.append(PinInfo(pin, pin_name, mode, usage, i, ctx))
                    try:
                        self.pin_numbers.add(str(int(pin)))
                    except Exception:
                        swallow('code_analyzer')
                       
    def _find_arrays(self, lines: List[str]) -> None:
        pattern = re.compile(
            r'(int|long|float|char|byte|uint\d+_t)\s+(\w+)\s*\[\s*(\d*)\s*\]')
           
        func_ranges = [(f.start_line, f.end_line, f.name) for f in self.functions]
       
        for i, line in enumerate(lines, 1):
            scope = 'global'
            for s, e, n in func_ranges:
                if s <= i <= e:
                    scope = n
                    break
            for m in pattern.finditer(line):
                t = m.group(1)
                size = int(m.group(3)) if m.group(3) else 0
                self.arrays.append(ArrayInfo(
                    m.group(2), t, str(size) if size else '?',
                    i, scope, size * self.type_size(t)))
                   
    def _calc_memory(self) -> None:
        vars_ram = sum(v.size_bytes for v in self.global_vars)
        arrs_ram = sum(a.size_bytes for a in self.arrays if a.scope == 'global')
        structs_ram = sum(s.size_bytes for s in self.structs)
       
        mem = MEMORY.get(self.platform, MEMORY['AVR'])
        code_size = sum(len(f.body) for f in self.functions) * 2
       
        self.memory = MemoryInfo(
            mem['ram'], vars_ram + arrs_ram + structs_ram,
            mem['flash'], code_size)
           
    def pins_summary(self) -> str:
        if not self.pin_numbers:
            return "Brak pinów"
        pins = sorted(self.pin_numbers, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else x))
        return f"📌 Piny ({len(pins)}): {', '.join(pins)}"
       
    def memory_summary(self) -> str:
        if not self.memory:
            return ""
        m = self.memory
        ram_pct = m.used_ram / m.total_ram * 100 if m.total_ram else 0
        flash_pct = m.used_flash / m.total_flash * 100 if m.total_flash else 0
        return (f"RAM: {m.used_ram}/{m.total_ram}B ({ram_pct:.1f}%)\n"
                f"Flash: ~{m.used_flash}/{m.total_flash}B ({flash_pct:.1f}%)")


# ============================================================================
# SYSTEM AUTOSAVE (bez zmian)
# ============================================================================