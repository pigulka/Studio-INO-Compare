# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: pyinstaller packaging/StudioINOcompare.spec --noconfirm
#   domyślnie folder (onedir) – szybszy start i mniej fałszywych alarmów antywirusa;
#   STUDIOINO_ONEFILE=1 buduje pojedynczy plik .exe.
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packaging"))
from core.version import APP_NAME  # noqa: E402
import make_version_info  # noqa: E402

version_file = None
if sys.platform.startswith("win"):
    version_file = str(make_version_info.write(ROOT / "build" / "version_info.txt"))

hidden = []
hidden += collect_submodules("serial")           # pyserial: backendy ładowane dynamicznie
hidden += collect_submodules("keyring.backends")  # magazyn poświadczeń (opcjonalny)
hidden += ["win32ctypes.core"] if sys.platform.startswith("win") else []

datas = [
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "CHANGELOG.md"), "."),
    (str(ROOT / "README.md"), "."),
]

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    excludes=["pytest", "numpy", "matplotlib", "PIL", "scipy", "pandas", "IPython", "unittest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

onefile = os.environ.get("STUDIOINO_ONEFILE") == "1"
icon = str(ROOT / "assets" / "icon.ico")

if onefile:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=APP_NAME, console=False,
              icon=icon, version=version_file, upx=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APP_NAME, console=False,
              icon=icon, version=version_file, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME, upx=False)
