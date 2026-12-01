# -*- coding: utf-8 -*-
"""Generuje plik zasobu wersji dla .exe (Właściwości → Szczegóły) z core/version.py."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.version import APP_NAME, FILE_VERSION, VERSION  # noqa: E402

TEMPLATE = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={fv},
    prodvers={fv},
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('041504B0', [
        StringStruct('CompanyName', ''),
        StringStruct('FileDescription', '{name} - edytor szkiców Arduino / ESP32'),
        StringStruct('FileVersion', '{dotted}'),
        StringStruct('InternalName', '{name}'),
        StringStruct('OriginalFilename', '{name}.exe'),
        StringStruct('ProductName', '{name}'),
        StringStruct('ProductVersion', '{version}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1045, 1200])])
  ]
)
"""


def write(path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE.format(fv=tuple(FILE_VERSION), name=APP_NAME, version=VERSION,
                                    dotted=".".join(map(str, FILE_VERSION))), encoding="utf-8")
    return path


if __name__ == "__main__":
    print(write(ROOT / "build" / "version_info.txt"))
