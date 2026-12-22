"""Application metadata and writable path resolution."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Dragonborn Control Center"
APP_SLUG = "DragonbornControlCenter"
APP_VERSION = "0.2.0"
APP_AUTHOR = "Personal Use Companion"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_root() -> Path:
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def get_app_data_dir() -> Path:
    """Return a writable per-user application data directory."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        path = Path(base) / APP_SLUG
    else:
        path = Path.home() / ".local" / "share" / APP_SLUG
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_local_skyrim_appdata_dir() -> Path:
    """Return Skyrim Special Edition's LocalAppData folder for plugins.txt / loadorder.txt."""
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local) / "Skyrim Special Edition"
    return Path.home() / ".local" / "share" / "Skyrim Special Edition"


def get_skyrim_saves_dir() -> Path:
    """Return Skyrim Special / Anniversary Edition's default Saves folder."""
    return Path.home() / "Documents" / "My Games" / "Skyrim Special Edition" / "Saves"


def get_config_path() -> Path:
    return get_app_data_dir() / "settings.json"


def get_database_path(mock_mode: bool = False) -> Path:
    filename = "mock_dev.db" if mock_mode else "app.db"
    return get_app_data_dir() / filename


def get_logs_dir() -> Path:
    path = get_app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_scripts_dir() -> Path:
    path = get_app_data_dir() / "scripts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_presets_dir() -> Path:
    path = get_app_data_dir() / "presets"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_exports_dir() -> Path:
    path = get_app_data_dir() / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path
