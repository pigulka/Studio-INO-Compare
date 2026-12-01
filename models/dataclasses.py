#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – models.dataclasses."""

import tkinter as tk
from typing import List, Tuple, Optional
from dataclasses import dataclass

@dataclass
class FunctionInfo:
    name: str
    return_type: str
    parameters: str
    start_line: int
    end_line: int
    body: str

@dataclass

class VariableInfo:
    name: str
    var_type: str
    value: str
    line: int
    scope: str
    size_bytes: int = 0

@dataclass

class PinInfo:
    pin_number: str
    pin_name: str
    mode: str
    usage: str
    line: int
    context: str

@dataclass

class DefineInfo:
    name: str
    value: str
    line: int

@dataclass

class StructInfo:
    name: str
    members: List[Tuple[str, str]]
    start_line: int
    end_line: int
    size_bytes: int = 0

@dataclass

class ArrayInfo:
    name: str
    arr_type: str
    size: str
    line: int
    scope: str
    size_bytes: int = 0

@dataclass

class LibraryInfo:
    name: str
    line: int
    is_local: bool = False

@dataclass

class MemoryInfo:
    total_ram: int
    used_ram: int
    total_flash: int
    used_flash: int

@dataclass

class FileTab:
    """Reprezentacja zakładki z plikiem"""
    tab_id: str
    path: Optional[str]
    content: str
    modified: bool
    cursor_pos: str
    button_frame: Optional[tk.Frame] = None
    button: Optional[tk.Button] = None
    mod_label: Optional[tk.Label] = None
    # FIX31: format pliku na dysku – zapis odtwarza go 1:1
    encoding: str = "utf-8"
    newline: str = "\n"
    bom: bool = False
    # FIX31: zakładka w trakcie ładowania / z błędem odczytu nie może być zapisana
    loading: bool = False
    load_error: Optional[str] = None
    # FIX32: tryb edycji (True) albo podglądu (False)
    editable: bool = True

@dataclass

class ValidationError:
    """Błąd walidacji składni"""
    line: int
    message: str
    severity: str  # 'error' lub 'warning'
    
@dataclass

class CompileIssue:
    file: str
    line: int
    col: int
    severity: str   # "error" / "warning" / "note"
    message: str

@dataclass

class DetectedBoard:
    name: str
    fqbn: str
    confidence: int  # 0..100
    reason: str


# ============================================================================
# ZARZĄDZANIE USTAWIENIAMI (bez zmian)
# ============================================================================

