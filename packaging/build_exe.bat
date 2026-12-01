@echo off
rem Buduje StudioINOcompare.exe (folder dist\StudioINOcompare). Uruchom z korzenia projektu:
rem     packaging\build_exe.bat
setlocal
cd /d "%~dp0\.."
if not exist .venv-build (
  py -3.12 -m venv .venv-build || goto :err
)
call .venv-build\Scripts\activate.bat || goto :err
python -m pip install --upgrade pip || goto :err
python -m pip install -r requirements.txt pyinstaller || goto :err
python tests\run_all.py || goto :err
python packaging\make_icon.py || goto :err
pyinstaller packaging\StudioINOcompare.spec --noconfirm --clean || goto :err
echo.
echo Test uruchomienia paczki (okno otworzy sie na chwile)...
if exist "%USERPROFILE%\.arduino_editor\selftest.txt" del "%USERPROFILE%\.arduino_editor\selftest.txt"
start /wait "" "dist\StudioINOcompare\StudioINOcompare.exe" --selftest
if errorlevel 1 goto :err
type "%USERPROFILE%\.arduino_editor\selftest.txt"
echo.
echo Gotowe: dist\StudioINOcompare\StudioINOcompare.exe
exit /b 0
:err
echo.
echo BLAD budowania (kod %errorlevel%).
exit /b 1
