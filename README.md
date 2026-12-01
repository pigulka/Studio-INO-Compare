# StudioINOcompare

Desktopowy edytor szkiców Arduino / ESP32 w Pythonie (Tkinter): edycja wielu
plików projektu, porównywanie wersji, analiza kodu, kompilacja i wgrywanie
przez **arduino-cli**, monitor portu szeregowego i asystent AI (OpenAI / Ollama).

## Uruchomienie

```bash
pip install -r requirements.txt   # pyserial – monitor portu i detekcja płytek
python run.py
```

Wymagany Python 3.10+ z Tkinterem. `arduino-cli` pobiera się automatycznie
przy pierwszej kompilacji. Ustawienia i logi: `~/.arduino_editor/`.

## Najważniejsze skróty

| Skrót | Akcja |
|---|---|
| Ctrl+O / Ctrl+S | Otwórz / Zapisz |
| **Ctrl+E** | Przełącz plik między trybem **Podgląd** (chroniony) i **Edycja** |
| Ctrl+F | Znajdź / zamień (także w plikach projektu) |
| Ctrl+D | Porównanie plików |
| Ctrl+Shift+V | Sprawdź składnię |
| Ctrl+M | Monitor portu |
| Ctrl+T | Motyw jasny / ciemny |

## Układ okna

```
┌ nagłówek: projekt › plik · [płytka · FQBN · port] · Sprawdź  Kompiluj  [Wgraj] ┐
│ pasek  │ pliki      │ widok: edytor / porównanie / setup / loop / AI │ analiza │
│ aktyw- │ projektu   ├────────────────────────────────────────────────┤         │
│ ności  │            │ panel dolny: Kompilacja | Monitor portu        │         │
└ pasek stanu: PODGLĄD/EDYCJA · plik · Ln, Kol · kodowanie · CRLF/LF · płytka ───┘
```

## Struktura kodu

| Katalog | Zawartość |
|---|---|
| `run.py` | punkt startowy |
| `ui/main_window.py` | okno główne `ArduinoEditor`: menu, skróty, logika plików, upload |
| `ui/layout.py` | nagłówek, pasek aktywności, panel dolny, pasek stanu, `ViewRouter` |
| `ui/theme.py` | motywy `graphite` / `graphite_light`, dobór czcionek (`Fonts`) |
| `ui/restyle.py` | wspólny płaski styl dla starszych paneli i dialogów |
| `ui/editors/` | `MultiFileEditor` (zakładki, Podgląd/Edycja), `CodeEditor` |
| `ui/panels/` | analiza, kompilacja, porównanie, monitor portu, pliki projektu, AI |
| `ui/dialogs/` | wyszukiwanie, detekcja płytek, test sieci |
| `ui/widgets/` | pole kodu, numery linii, kolorowanie składni, ikony |
| `controllers/` | `BuildController` – kompilacja przez arduino-cli |
| `cli/` | wrapper arduino-cli i parser wyników |
| `core/` | konfiguracja, `file_io` (kodowanie/CRLF), stałe, diagnostyka portów, AI |
| `analyzers/` | analiza kodu, walidacja składni i zaawansowana |
| `tools/autosave.py` | autosave |
| `tests/` | testy regresji |

`self.notebook` w oknie głównym to `ViewRouter` – zachowuje dawne API
`ttk.Notebook` (`select(4)`, `index("end")`, `tab(i, "text")`), więc stary kod
przełączający zakładki działa bez zmian.

## Wersja .exe (Windows)

```bat
packaging\build_exe.bat
```

Skrypt tworzy środowisko, uruchamia testy, buduje `dist\StudioINOcompare\StudioINOcompare.exe`
i sprawdza go poleceniem `--selftest`. Pojedynczy plik zamiast folderu:
`set STUDIOINO_ONEFILE=1` przed budowaniem. Na GitHubie ten sam proces robi
workflow `build-windows` (archiwum ZIP + SHA256SUMS.txt jako artefakt).
Ikony odtwarza `python packaging/make_icon.py`. Klucz API przechowuje
systemowy magazyn poświadczeń (pakiet `keyring`), a nie plik ustawień.

## Testy

```bash
python tests/run_all.py                 # Windows / macOS
xvfb-run -a python3 tests/run_all.py    # Linux bez ekranu
```

Opcjonalnie `pip install ruff` – test FIX33 sprawdza wtedy też brak
niezdefiniowanych nazw w całym projekcie.

Historia zmian: [CHANGELOG.md](CHANGELOG.md).
