"""Skyrim Special / Anniversary Edition installation & executable version discovery."""

from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path

from core.paths import get_local_skyrim_appdata_dir
from discovery.models import SkyrimInstallation
from discovery.steam_discovery import (
    SKYRIM_SE_APP_ID,
    discover_steam_libraries,
    find_steam_app_install_dir,
    find_steam_install_path,
)

logger = logging.getLogger(__name__)

CANDIDATE_EXECUTABLES = ("SkyrimSE.exe", "SkyrimAE.exe", "Skyrim.exe")


def read_windows_file_version(file_path: Path) -> str:
    """Read the PE FileVersion string from a Windows executable via Win32 Version API."""
    if sys.platform != "win32" or not file_path.exists():
        return ""
    try:
        version_dll = ctypes.windll.version
        path_str = str(file_path)
        size = version_dll.GetFileVersionInfoSizeW(path_str, None)
        if not size:
            return ""
        buf = ctypes.create_string_buffer(size)
        if not version_dll.GetFileVersionInfoW(path_str, 0, size, buf):
            return ""

        class VS_FIXEDFILEINFO(ctypes.Structure):
            _fields_ = [
                ("dwSignature", ctypes.c_uint32),
                ("dwStrucVersion", ctypes.c_uint32),
                ("dwFileVersionMS", ctypes.c_uint32),
                ("dwFileVersionLS", ctypes.c_uint32),
                ("dwProductVersionMS", ctypes.c_uint32),
                ("dwProductVersionLS", ctypes.c_uint32),
                ("dwFileFlagsMask", ctypes.c_uint32),
                ("dwFileFlags", ctypes.c_uint32),
                ("dwFileOS", ctypes.c_uint32),
                ("dwFileType", ctypes.c_uint32),
                ("dwFileSubtype", ctypes.c_uint32),
                ("dwFileDateMS", ctypes.c_uint32),
                ("dwFileDateLS", ctypes.c_uint32),
            ]

        lp_buf = ctypes.c_void_p()
        u_len = ctypes.c_uint(0)
        if not version_dll.VerQueryValueW(buf, "\\", ctypes.byref(lp_buf), ctypes.byref(u_len)):
            return ""
        if not lp_buf.value or u_len.value < ctypes.sizeof(VS_FIXEDFILEINFO):
            return ""
        info = ctypes.cast(lp_buf, ctypes.POINTER(VS_FIXEDFILEINFO)).contents
        major = (info.dwFileVersionMS >> 16) & 0xFFFF
        minor = info.dwFileVersionMS & 0xFFFF
        build = (info.dwFileVersionLS >> 16) & 0xFFFF
        rev = info.dwFileVersionLS & 0xFFFF
        return f"{major}.{minor}.{build}.{rev}"
    except Exception as exc:
        logger.warning("Could not read file version for %s: %s", file_path, exc)
        return ""


def _find_executable(install_dir: Path) -> Path | None:
    for name in CANDIDATE_EXECUTABLES:
        candidate = install_dir / name
        if candidate.is_file():
            return candidate
    return None


def _find_case_insensitive_file(directory: Path, filename: str) -> Path | None:
    direct = directory / filename
    if direct.is_file():
        return direct
    if not directory.is_dir():
        return None
    target = filename.lower()
    for child in directory.iterdir():
        if child.is_file() and child.name.lower() == target:
            return child
    return None


def read_ccc_file(ccc_path: Path | None) -> list[str]:
    """Read plugin filenames listed in Skyrim.ccc (preserving order)."""
    if not ccc_path or not ccc_path.is_file():
        return []
    result: list[str] = []
    seen: set[str] = set()
    try:
        for line in ccc_path.read_text(encoding="utf-8", errors="replace").splitlines():
            name = line.strip()
            if not name or name.startswith("#"):
                continue
            key = name.lower()
            if key not in seen:
                seen.add(key)
                result.append(name)
    except OSError as exc:
        logger.warning("Failed to read %s: %s", ccc_path, exc)
    return result


def discover_skyrim_installation(
    manual_dir: str | Path | None = None,
    manual_plugins_txt: str | Path | None = None,
    manual_loadorder_txt: str | Path | None = None,
) -> SkyrimInstallation:
    """Discover Skyrim SE/AE installation directory, version, and configuration files."""
    install = SkyrimInstallation()
    install.steam_path = find_steam_install_path()
    install.steam_library_paths = discover_steam_libraries(install.steam_path)

    candidate_dir: Path | None = None
    source = "none"

    if manual_dir:
        mpath = Path(manual_dir).expanduser()
        if mpath.is_dir():
            candidate_dir = mpath
            source = "manual"
        else:
            install.warnings.append(f"Configured manual Skyrim directory does not exist: {mpath}")

    if candidate_dir is None:
        steam_game = find_steam_app_install_dir(SKYRIM_SE_APP_ID, install.steam_library_paths)
        if steam_game is not None:
            candidate_dir = steam_game
            source = "steam_registry"

    if candidate_dir is None:
        for lib in install.steam_library_paths:
            common = lib / "steamapps" / "common" / "Skyrim Special Edition"
            if common.is_dir():
                candidate_dir = common
                source = "common_path"
                break

    if candidate_dir is None:
        install.warnings.append(
            "Skyrim Special/Anniversary Edition installation could not be auto-detected. "
            "Select the installation directory manually in Settings."
        )
        return install

    install.install_dir = candidate_dir
    install.detection_source = source
    install.executable_path = _find_executable(candidate_dir)
    if install.executable_path is not None:
        install.executable_version = read_windows_file_version(install.executable_path)
    else:
        install.warnings.append(f"No Skyrim executable found inside {candidate_dir}")

    data_dir = candidate_dir / "Data"
    if not data_dir.is_dir():
        # Handle case-insensitive directory naming if user picked odd path.
        for child in candidate_dir.iterdir():
            if child.is_dir() and child.name.lower() == "data":
                data_dir = child
                break
    if data_dir.is_dir():
        install.data_dir = data_dir
        install.detected = True
    else:
        install.warnings.append(f"Data directory not found inside {candidate_dir}")
        return install

    # Locate Skyrim.ccc in install root (standard SE/AE location) or Data folder
    ccc_path = _find_case_insensitive_file(candidate_dir, "Skyrim.ccc")
    if ccc_path is None:
        ccc_path = _find_case_insensitive_file(data_dir, "Skyrim.ccc")
    install.ccc_file_path = ccc_path

    # Locate plugins.txt / loadorder.txt
    local_appdata = get_local_skyrim_appdata_dir()
    if manual_plugins_txt:
        p = Path(manual_plugins_txt).expanduser()
        if p.is_file():
            install.plugins_txt_path = p
        else:
            install.warnings.append(f"Manual plugins.txt not found: {p}")
    else:
        install.plugins_txt_path = _find_case_insensitive_file(local_appdata, "plugins.txt")

    if manual_loadorder_txt:
        lo = Path(manual_loadorder_txt).expanduser()
        if lo.is_file():
            install.loadorder_txt_path = lo
        else:
            install.warnings.append(f"Manual loadorder.txt not found: {lo}")
    else:
        install.loadorder_txt_path = _find_case_insensitive_file(local_appdata, "loadorder.txt")

    # Detect Creation Club / Anniversary Edition content dynamically from Data + Skyrim.ccc
    ccc_entries = read_ccc_file(install.ccc_file_path)
    data_files_lower = {
        f.name.lower(): f.name
        for f in data_dir.iterdir()
        if f.is_file() and f.suffix.lower() in {".esm", ".esp", ".esl"}
    }
    cc_found: list[str] = []
    seen_cc: set[str] = set()
    for entry in ccc_entries:
        key = entry.lower()
        if key in data_files_lower and key not in seen_cc:
            seen_cc.add(key)
            cc_found.append(data_files_lower[key])
    # Also include any cc*.esm / cc*.esl / cc*.esp files physically present in Data
    for key, real_name in sorted(data_files_lower.items()):
        if key.startswith("cc") and key not in seen_cc:
            seen_cc.add(key)
            cc_found.append(real_name)

    install.creation_club_plugins = cc_found
    install.anniversary_content_detected = bool(
        install.executable_version.startswith("1.6.") or len(cc_found) > 4
    )
    return install
