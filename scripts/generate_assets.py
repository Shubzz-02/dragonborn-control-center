"""Generate original application icon (.ico) and PyInstaller Windows version info file."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtGui import QGuiApplication

from core.paths import APP_AUTHOR, APP_NAME, APP_VERSION
from ui.icons import make_app_pixmap


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    assets_dir = root / "assets"
    assets_dir.mkdir(exist_ok=True)
    version = os.environ.get("DCC_VERSION", APP_VERSION).strip().lstrip("v") or APP_VERSION

    app = QGuiApplication.instance() or QGuiApplication([])
    _ = app
    pix = make_app_pixmap(256)
    png_path = assets_dir / "app_icon.png"
    ico_path = assets_dir / "app_icon.ico"
    pix.save(str(png_path), "PNG")
    # Save multi-size ICO using PySide6 if supported; otherwise write PNG-backed ICO container.
    if not pix.save(str(ico_path), "ICO"):
        # Standard Vista+ PNG-in-ICO single-image wrapper
        import struct

        png_bytes = png_path.read_bytes()
        header = struct.pack("<HHH", 0, 1, 1)
        entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png_bytes), 22)
        ico_path.write_bytes(header + entry + png_bytes)

    parts = (version.split(".") + ["0", "0", "0", "0"])[:4]
    ver_tuple = tuple(int(p) for p in parts)
    version_file = root / "version_info.txt"
    version_file.write_text(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', '{APP_AUTHOR}'),
          StringStruct('FileDescription', '{APP_NAME}'),
          StringStruct('FileVersion', '{version}'),
          StringStruct('InternalName', 'DragonbornControlCenter'),
          StringStruct('OriginalFilename', 'DragonbornControlCenter.exe'),
          StringStruct('ProductName', '{APP_NAME}'),
          StringStruct('ProductVersion', '{version}')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""",
        encoding="utf-8",
    )
    print(f"Generated {ico_path} and {version_file} (version {version})")


if __name__ == "__main__":
    main()
