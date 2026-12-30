# Historia zmian – StudioINOcompare

Jeden plik zamiast osobnych raportów FIX17–FIX34 (usuniętych w FIX35).

## FIX44 – arduino-cli 1.6.1 z wpisanymi sumami
- **Wersja arduino-cli 1.0.4 → 1.6.1** (najnowsza wg strony Arduino). Sprawdzone
  na prawdziwym pliku: pobranie, weryfikacja SHA-256, rozpakowanie i `arduino-cli version`
  (Linux x86_64). Flagi używane przez program (`--fqbn`, `--port`, `--verbose`,
  `--format json`) działają bez zmian.
- **Sumy SHA-256 wpisane w kod** (`ArduinoCLIManager.PINNED_SHA256`) dla Windows,
  Linux (x86_64, ARM64) i macOS (x86_64, ARM64); zgodne z plikami z wydania GitHub.
  Podmiana pliku checksums na serwerze nic nie zmienia. Dla wersji bez wpisu
  program wraca do sum pobieranych z wydania.
- **macOS naprawiony:** archiwum to `.tar.gz` (kod szukał `.zip`), dodana też
  osobna paczka ARM64 (Apple Silicon) i Linux ARM64.
- **`core list --format json`:** nowe arduino-cli zwraca `{"platforms": [...]}`,
  a kod zakładał listę – sprawdzanie zainstalowanych rdzeni działało tylko dzięki
  awaryjnemu odczytowi tekstu. Teraz czyta oba formaty.
- Przy aktualizacji wersji trzeba zaktualizować `PINNED_SHA256`
  (`<wersja>-checksums.txt` z wydania).
- Test: `tests/test_fix44_cli_version.py`; z `STUDIOINO_ONLINE_TESTS=1` robi też
  prawdziwe pobranie. Nie sprawdzono: kompilacji i wgrywania na płytkę
  (sesja nie ma dostępu do `downloads.arduino.cc`, więc bez indeksu rdzeni).
- Otwarte z audytu: niezależne źródło sum (CDN Arduino), ciche wyjątki w logu
  DEBUG, duże pliki (serial_monitor 1508 linii, main_window 1406).

## FIX43 – limity i walidacja wejścia (po audycie FIX41)
- **Limity rozmiaru plików:** porównanie dwóch plików (do 5 MB) i wczytanie pliku do
  panelu AI Online (do 512 KB) przechodzą przez `core/file_io.read_text_file`,
  więc duży albo binarny plik daje czytelny błąd zamiast zawieszenia okna.
  Przy okazji porównanie czyta też pliki w cp1250 (wcześniej tylko UTF-8).
- **Załączniki AI Chat** (log, zaznaczenie, plik) są przycinane do 200 000 znaków
  każdy, z adnotacją o ucięciu – jedno zapytanie nie wyśle megabajtów do API.
- **Adres AI tylko http/https:** `core/ai/http_json` odrzuca `file:`, `ftp:` i inne
  schematy (adres bywa wczytany z `settings.json`).
- Drobiazgi: port zaczynający się od „-” nie trafia do `esptool`; wyjątki
  w `cli/arduino_cli.py` mają łańcuch przyczyn (`raise … from e`).
- Test: `tests/test_fix43_limits_urls.py`. Otwarte z audytu: pkt 4 (źródło sumy
  kontrolnej, wersja arduino-cli), 7 (ciche wyjątki w logu DEBUG), 8 (duże pliki).

## FIX42 – prywatność AI i pobieranie arduino-cli (po audycie FIX41)
- **Historia czatu AI:** rozmowy ONLINE domyślnie **nie są zapisywane na dysku**
  (checkbox „Zapisuj rozmowy ONLINE na dysku” w AI Chat; po wyłączeniu istniejący
  plik jest kasowany). LOCAL zapisuje jak dotąd. Historia wygasa po 30 dniach
  (`ai_chat_retention_days`, 0 = bez wygasania), pliki mają prawa 0600 (Linux/macOS).
  Ustawienia: `ai_chat_save_online`, `ai_chat_save_local`, `ai_chat_retention_days`.
- **Zgoda na wysyłanie kodu do OpenAI:** przy pierwszej wysyłce w trybie ONLINE
  (AI Chat i panel AI Online) okno ostrzega, że do API mogą pójść log, zaznaczenie
  i plik (hasła WiFi, klucze), oraz podpowiada tryb LOCAL. Zgoda jest zapamiętana
  (`ai_online_consent`); odmowa niczego nie wysyła.
- **Pobieranie arduino-cli:** strumieniowo, limit 30 s bez danych, 600 s łącznie,
  200 MB maksimum, kontrola zgodności rozmiaru z `Content-Length`; niepełny plik
  jest usuwany (wcześniej `urlretrieve` mógł wisieć bez końca).
- Nowy moduł `core/ai/privacy.py`; test `tests/test_fix42_privacy_download.py`.
- Audyt: `claude/AUDYT_FIX41.md` (w projekcie). Pozostałe punkty audytu (4–9) bez zmian.

## FIX41 – poprawki po logach z prawdziwego komputera
- Analiza `settings.json` i `arduino_editor.log` z Windowsa potwierdziła, że
  aktualny kod poprawnie wczytuje istniejące ustawienia (motyw graphite,
  porty, opcje płytki ESP32) i że log ma poziom INFO.
- **Nazwa modelu OpenAI:** w ustawieniach było `gpt-4-mini` (taki model nie
  istnieje), więc tryb ONLINE kończyłby się błędem 404. Znane literówki
  (`gpt-4-mini`, `gpt4o-mini`, …) są poprawiane przy wczytaniu ustawień
  (`gpt-4-mini` → `gpt-4o-mini`).
- **Komunikat 404 z OpenAI** podaje nazwę modelu i mówi, co zrobić (wybrać
  model z listy w zakładce AI Online).
- Komplet testów (20/20) przechodzi też na Pythonie 3.14.6 – takiej wersji używa
  komputer, z którego pochodziły logi.
- Błędy w logu z 1–2 października (`WatkowyStart … 'args'`, `_bind_editor_events`,
  `SimpleNamespace … 'modified'`, autosave „too many values”) pochodzą ze
  starszych wersji i od FIX31–FIX34 się nie powtarzają.

## FIX40 – wydanie .exe (PyInstaller)
- **Punkt wejścia `run.py` gotowy na paczkę:** `--version`, `--selftest` (okno,
  widoki, ikona, zasoby; kod wyjścia 0 = OK, wynik także w pliku, bo .exe bez
  konsoli nie ma gdzie pisać) oraz widoczny komunikat z ścieżką logu, gdy start
  się nie uda (wcześniej błąd znikał razem z konsolą).
- **`core/version.py`:** jedno źródło wersji (`FIX40`, wersja pliku 1.40.0),
  `is_frozen()` i `resource_path()` (zasoby z `_MEIPASS` w paczce).
  „O programie” czyta wersję stąd.
- **Ikona:** logo „</>” w `assets/icon.ico` (16–256 px) i `icon.png`,
  generowane czystym Pythonem (`packaging/make_icon.py`, bez Pillow). Ustawiana
  w oknie głównym i dialogach; na Windows osobny identyfikator aplikacji, więc
  pasek zadań pokazuje ikonę programu, a nie python.exe.
- **`packaging/StudioINOcompare.spec`:** folder (onedir) domyślnie – szybszy start
  i mniej fałszywych alarmów antywirusa; `STUDIOINO_ONEFILE=1` daje pojedynczy
  plik. Ukryte importy pyserial i keyring, zasoby, metadane wersji w .exe.
- **Skrypty:** `packaging/build_exe.bat` (testy → build → selftest .exe) oraz
  workflow `.github/workflows/build-windows.yml` (Windows: testy, build,
  selftest, archiwum ZIP + SHA256SUMS.txt).
- **Brak `pip install` w paczce:** w .exe `sys.executable` to sam program, więc
  „zainstaluj pyserial” uruchomiłoby drugą kopię aplikacji; teraz komunikat.
- Sprawdzone: próbny build tego specu na Linuksie uruchamia się i przechodzi
  selftest. Budowanie .exe pod Windows wymaga Windowsa (skrypt/CI).
- Test: `tests/test_fix40_packaging.py`.

## FIX39 – architektura: potok kompilacji bez GUI, rozbity main_window
- **`core/build_pipeline.py`:** kroki bootstrap → compile → upload bez Tkintera
  (liczniki błędów i ostrzeżeń, oznaczanie linii, klasyfikacja przyczyny,
  składanie logu, wykrycie niezgodności ESP32). Można je testować z udawanym arduino-cli.
- **`BuildController.upload()`:** cała logika uploadu (360 linii) wyszła z
  `ArduinoEditor.upload_current`. W oknie zostały tylko zapis plików, wybór portu
  i walidacja FQBN. Kompilacja i upload dzielą ten sam kod zamiast dwóch kopii.
- **`ui/main_window.py` 3539 → ~1400 linii.** 72 metody przeniesione bez zmian
  do mixinów w `ui/mixins/`: `logs`, `board` (port/FQBN/wykrywanie chipa), `files`
  (otwórz/zapisz/ostatnie), `theme`, `layout` (widoki i panele), `ai`.
  Klasa `ArduinoEditor` dziedziczy po nich, więc reszta kodu i skróty działają jak dotąd.
- **Naprawione przy okazji:**
  - po nieudanej kompilacji z włączoną auto-analizą AI pasek postępu nigdy się
    nie zatrzymywał (funkcja kończyła się przed `stop_busy`);
  - auto-analiza przekazywała cały log jako parametr `kind` (trafiał do logu aplikacji);
  - upload nie pokazywał paska postępu (teraz tak jak kompilacja).
- Testy: `tests/test_fix39_build_pipeline.py` – potok bez GUI oraz upload w
  oknie z udawanym CLI (sukces, błąd kompilacji, błąd uploadu ESP32, wyjątek CLI,
  zamknięcie monitora portu, blokada równoległa, błąd infrastruktury) + kontrola,
  że żadna metoda nie jest zdublowana między plikami.

## FIX38 – jeden silnik AI
- **`core/ai/engine.py`** zastępuje cztery osobne implementacje HTTP (router LOCAL,
  `OpenAIClient`, panel „AI Online”, panel „AI lokalne”): wspólne limity czasu
  (domyślnie 120 s, ustawienie `ai_timeout_s`), wspólna obsługa błędów i jedno
  miejsce czytające ustawienia (`resolve_local`). `AIRouter` i `OpenAIClient`
  zostały jako cienkie nakładki, więc reszta kodu działa bez zmian.
- **Naprawa: załączniki w ONLINE.** Do OpenAI szła sama historia rozmowy, więc
  log kompilacji, zaznaczenie i plik doklejane przez AI Chat nigdy tam nie
  docierały. Teraz ostatnia wiadomość jest wysyłana w pełnej wersji (w historii
  zostaje krótka).
- **LOCAL z historią:** Ollama przez `/api/chat` (z automatycznym wyjątkiem na
  `/api/generate` dla starych wersji), Open WebUI / LM Studio przez
  `/chat/completions`. Zużycie tokenów z obu źródeł.
- **Parametry OpenAI zależne od modelu:** rodzina gpt-5 / o-series dostaje
  `max_completion_tokens` (4000) bez `temperature`; starsze modele `max_tokens`
  i `temperature`.
- **Czytelne błędy** po polsku: 401 (klucz), 429 (limit/środki), 5xx, brak
  połączenia (z podpowiedzią o `ollama serve`), przekroczenie czasu; treść błędu
  z API skrócona do 300 znaków.
- **Jedna konfiguracja modelu lokalnego:** panel „AI lokalne” i AI Chat czytają
  i zapisują ten sam model/adres (wcześniej panel miał osobny, nieużywany
  klucz `ai_model` i ignorował `settings.json`). Lista modeli Ollama respektuje
  `local_ai_url`.
- Test: `tests/test_fix38_ai_engine.py` (lokalny serwer HTTP; 30 sprawdzeń).

## FIX37 – bezpieczeństwo i logowanie
- **Klucz OpenAI poza settings.json.** Klucz (i klucz lokalnego AI) trafia do
  systemowego magazynu poświadczeń (Menedżer poświadczeń Windows / Pęk kluczy /
  Secret Service) przez pakiet `keyring`. Kolejność odczytu: zmienna
  `OPENAI_API_KEY` → magazyn → settings.json (tylko gdy magazyn niedostępny).
  Klucz zapisany wcześniej jawnym tekstem jest przy pierwszym odczycie
  przenoszony do magazynu i usuwany z pliku. Panel AI Online pokazuje, gdzie
  klucz został zapisany. Historia czatu AI nadal jest zwykłym plikiem.
- **Pobieranie arduino-cli:** przed instalacją pobierana jest oficjalna suma
  SHA-256 z wydania GitHub; niezgodny lub niezweryfikowany plik jest odrzucany
  i usuwany. Rozpakowanie odrzuca ścieżki bezwzględne, `..` oraz dowiązania
  w archiwum (path traversal).
- **Log:** jedna konfiguracja (`core/config.py`), plik rotowany 2 MB × 3,
  domyślnie INFO; `STUDIOINO_DEBUG=1` włącza DEBUG. Usunięty zdublowany `basicConfig`.
- **Błędy nie znikają po cichu:** 263 bloki `except Exception: pass` zapisują
  teraz wyjątek w logu (DEBUG, `core/safe.py`); 10 gołych `except:` zamieniono
  na `except Exception:` (nie przechwytują już Ctrl+C / wyjścia z programu).
- Nowa zależność opcjonalna: `keyring` (w requirements.txt). Test: `tests/test_fix37_security.py`.

## FIX36 – kompilacja zawsze z aktualnym kodem, płynny log
- **Zapis przed kompilacją i wgraniem.** arduino-cli kompiluje pliki z dysku,
  a program wcześniej ich nie zapisywał – niezapisane zmiany z edytora nie
  trafiały do kompilacji ani na płytkę (wgrywana była stara wersja).
  Teraz zmodyfikowane pliki projektu są zapisywane automatycznie (z zachowaniem
  kodowania i CRLF), a log pokazuje „Zapisano przed kompilacją: …”.
  Menu Edycja → „Zapisuj pliki przed kompilacją i wgraniem”; po wyłączeniu
  program pyta: Zapisz / Kontynuuj bez zapisu / Anuluj.
- **Log kompilacji przez kolejkę:** zamiast osobnego zdarzenia GUI na każdą
  linię (tysiące przy --verbose) – wstawianie paczkami; limit 20 000 linii w konsoli.
- **Watchdog arduino-cli:** zawieszony proces jest zatrzymywany po limicie
  czasu (wcześniej limit działał dopiero po zamknięciu wyjścia procesu).
- **Monitor portu:** tekst bez znaku końca linii (np. znak zachęty „> ”)
  pojawia się po 150 ms ciszy, a nie dopiero po rozłączeniu; znacznik czasu
  tylko na początku linii; usunięty zdublowany kod, który przy błędzie
  mógł wypisać linię dwa razy.

## FIX35 – nowoczesny interfejs „graphite” i porządki
- Nowy motyw **graphite** (ciemny) i **graphite light** (jasny, Ctrl+T); stare
  motywy `deep_black` / `dark_blue` są automatycznie migrowane.
- Nowy układ okna (`ui/layout.py`): nagłówek z nazwą projektu, płytką/FQBN/portem
  i akcjami Sprawdź / Kompiluj / Wgraj; pasek aktywności po lewej (Edytor,
  Porównanie, setup(), loop(), AI Chat, AI Online, AI lokalne); panel plików;
  panel dolny (Kompilacja | Monitor portu); panel Analizy z wyborem sekcji;
  pasek stanu (tryb, Ln/Kol, kodowanie, końce linii, płytka).
- Panele pliki / analiza / dolny można ukrywać (zapamiętywane w ustawieniach).
- Ikony wektorowe rysowane na Canvas (`ui/widgets/icons.py`) zamiast emoji.
- Edytor: zakładki z kłódką/ołówkiem i kropką zmian, przełącznik segmentowy
  Podgląd/Edycja, baner trybu podglądu, pomarańczowa krawędź i pasek stanu
  w trybie edycji, podświetlenie bieżącej linii, czcionka mono dobierana
  z systemu (Cascadia Code → Consolas → …).
- Lista plików projektu z plakietkami typu (INO/H/CPP…), klik otwiera plik.
- Panel kompilacji: log obok listy problemów; pasek postępu tylko w trakcie pracy.
- `ui/restyle.py`: wspólny płaski styl dla starszych paneli i okien dialogowych.
- Naprawione: pionowy pasek przewijania edytora nie przesuwał się; porównanie
  pokazywało tylko jedną kolumnę kodu; pusta zakładka „Nowy” zostawała po
  otwarciu projektu.
- `ViewRouter` zachowuje dawne API `notebook.select(4)` / `tab(i, "text")`.
- Porządki: usunięte raporty FIX*.txt, nieaktualne mapy projektu,
  nieużywany `core/ai_utils.py`, zduplikowane stałe w `ui/theme.py`,
  powielany w 17 modułach blok importu pyserial, ~650 nieużywanych importów.
  Testy przeniesione do `tests/` + `tests/run_all.py`.

## FIX31–FIX34 – audyt i naprawy (2026-11-10)
- FIX31: bezpieczny odczyt/zapis (`core/file_io.py`) – cp1250, BOM i CRLF
  zachowane bajt w bajt; blokada zapisu zakładek z błędem odczytu; „Tak” przy
  zamykaniu zakładki naprawdę zapisuje; zamykanie pyta o wszystkie zmodyfikowane
  zakładki; ustawienia nie przepadają (zaległy zapis, zapis atomowy).
- FIX32: przełącznik Podgląd / Edycja (Ctrl+E), ustawienie
  „Otwieraj pliki w trybie podglądu”.
- FIX33: brakujące importy po podziale monolitu (Sprawdź składnię, folder logów,
  test sieci, wybór FQBN, autosave, strip_ansi, proxy); nowy `NetTools`.
- FIX34: baza VID:PID bez nadpisanych kluczy (CH340/CP210x/FTDI z alternatywami);
  monitor portu wyświetla dane (wcześniej TypeError w `after()`); upload zamyka
  monitor portu; blokada równoległych operacji arduino-cli.

## FIX17–FIX30 (skrót wcześniejszych raportów)
- FIX17: przywrócona `_bind_editor_events()` usunięta w FIX16.
- FIX18: regresja funkcjonalna (tytuł, zakładki, analiza, diff).
- FIX19: niezawodne kolorowanie składni (invalidate cache, <<Modified>>).
- FIX20: porównanie/diff – pusty plik jako poprawne wejście, synchronizacja widoków.
- FIX21: nawigacja wynik analizy → linia w edytorze, walidacja zaawansowana.
- FIX22: domyślny model ONLINE `gpt-5.4-mini` + migracja z `gpt-5-mini`.
- FIX23–FIX24: diagnostyka sterowników USB-UART w Windows PnP (CH340 kod 28), UTF-8 w PowerShell.
- FIX25: pełna diagnostyka błędów Arduino CLI i klasyfikacja przyczyn.
- FIX26: AI bez pakietu `requests` (`core/ai/http_json.py`).
- FIX27–FIX28: Ollama opcjonalna, automatyczny fallback na ONLINE, synchronizacja modelu.
- FIX29–FIX30: po otwarciu projektu otwierany jest tylko główny `.ino`
  (masowe otwieranie z FIX29 wycofane – zawieszało GUI).
