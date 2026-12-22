"""Steam installation and library folder discovery (Windows Registry + VDF)."""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

# Valve Steam AppID for The Elder Scrolls V: Skyrim Special Edition (also used by AE upgrade)
SKYRIM_SE_APP_ID = "489830"


def _unescape_vdf(value: str) -> str:
    return value.replace("\\\\", "\\").replace('\\"', '"')


def parse_vdf_simple(text: str) -> dict[str, object]:
    """Parse Valve KeyValues (VDF/ACF) text into nested dictionaries.

    Handles quoted keys/values, escaped backslashes, and comments.
    """
    tokens = re.findall(r'"(?:\\.|[^"\\])*"|[{}]', text)
    pos = 0

    def parse_block() -> dict[str, object]:
        nonlocal pos
        result: dict[str, object] = {}
        while pos < len(tokens):
            tok = tokens[pos]
            if tok == "}":
                pos += 1
                return result
            if tok == "{":
                pos += 1
                continue
            key = _unescape_vdf(tok[1:-1])
            pos += 1
            if pos >= len(tokens):
                break
            nxt = tokens[pos]
            if nxt == "{":
                pos += 1
                result[key] = parse_block()
            elif nxt == "}":
                break
            else:
                result[key] = _unescape_vdf(nxt[1:-1])
                pos += 1
        return result

    # Strip single-line comments outside quotes carefully.
    cleaned_lines = []
    for line in text.splitlines():
        if line.lstrip().startswith("//"):
            continue
        cleaned_lines.append(line)
    tokens = re.findall(r'"(?:\\.|[^"\\])*"|[{}]', "\n".join(cleaned_lines))
    pos = 0
    return parse_block()


def find_steam_install_path() -> Path | None:
    """Locate Steam root directory using Windows registry with safe fallbacks."""
    if sys.platform == "win32":
        import winreg

        registry_candidates = [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ]
        for hive, subkey, value_name in registry_candidates:
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    raw, _ = winreg.QueryValueEx(key, value_name)
                    if raw:
                        path = Path(str(raw)).expanduser()
                        if path.exists():
                            return path
            except OSError:
                continue

    fallback_paths = [
        Path(r"C:\Program Files (x86)\Steam"),
        Path(r"C:\Program Files\Steam"),
        Path(r"D:\Steam"),
        Path(r"D:\SteamLibrary"),
    ]
    for candidate in fallback_paths:
        if (candidate / "steamapps").exists():
            return candidate
    return None


def discover_steam_libraries(steam_path: Path | None = None) -> list[Path]:
    """Return all Steam library root folders found via libraryfolders.vdf."""
    root = steam_path or find_steam_install_path()
    libraries: list[Path] = []
    seen: set[str] = set()

    def add_lib(path: Path) -> None:
        try:
            norm = str(path.resolve()).lower()
        except OSError:
            norm = str(path).lower()
        if norm not in seen and path.exists():
            seen.add(norm)
            libraries.append(path)

    if root is not None:
        add_lib(root)
        vdf_candidates = [
            root / "steamapps" / "libraryfolders.vdf",
            root / "config" / "libraryfolders.vdf",
        ]
        for vdf_path in vdf_candidates:
            if not vdf_path.exists():
                continue
            try:
                data = parse_vdf_simple(vdf_path.read_text(encoding="utf-8", errors="replace"))
            except Exception as exc:
                logger.warning("Failed to parse %s: %s", vdf_path, exc)
                continue

            folders = data.get("libraryfolders")
            if not isinstance(folders, dict):
                folders = data.get("LibraryFolders")
            if not isinstance(folders, dict):
                continue

            for key, entry in folders.items():
                if not key.isdigit():
                    continue
                if isinstance(entry, str):
                    add_lib(Path(entry))
                elif isinstance(entry, dict):
                    path_val = entry.get("path")
                    if isinstance(path_val, str) and path_val:
                        add_lib(Path(path_val))

    return libraries


def find_steam_app_install_dir(
    app_id: str,
    libraries: list[Path] | None = None,
) -> Path | None:
    """Locate a Steam game install path by reading appmanifest_<app_id>.acf."""
    libs = libraries if libraries is not None else discover_steam_libraries()
    manifest_name = f"appmanifest_{app_id}.acf"

    for lib in libs:
        manifest_path = lib / "steamapps" / manifest_name
        if not manifest_path.exists():
            continue
        try:
            data = parse_vdf_simple(manifest_path.read_text(encoding="utf-8", errors="replace"))
            app_state = data.get("AppState")
            if isinstance(app_state, dict):
                installdir = app_state.get("installdir")
                if isinstance(installdir, str) and installdir:
                    game_path = lib / "steamapps" / "common" / installdir
                    if game_path.exists():
                        return game_path
        except Exception as exc:
            logger.warning("Failed to parse manifest %s: %s", manifest_path, exc)

    return None
