"""core.parsers

Adapter modułu po split r50.

W monolicie r50 funkcja `parse_arduino_cli_output()` była globalna.
Po podziale na paczki logicznie siedzi w `cli/arduino_cli.py`.

Natomiast kontroler (`controllers/build_controller.py`) importuje ją jako:

    from core.parsers import parse_arduino_cli_output

Żeby zachować stabilną ścieżkę importu i nie robić dublowania kodu,
ten plik po prostu re-eksportuje funkcję z modułu CLI.
"""

from __future__ import annotations

from cli.arduino_cli import parse_arduino_cli_output

__all__ = ["parse_arduino_cli_output"]
