"""Game detection and launching service."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from core.config import AppConfig
from discovery.load_order import resolve_load_order
from discovery.models import LoadOrderEntry, SkyrimInstallation
from discovery.plugin_discovery import discover_plugins
from discovery.skyrim_discovery import discover_skyrim_installation

logger = logging.getLogger(__name__)


class GameDetectionService:
    """Discovers Skyrim SE/AE, resolves plugin counts, and opens game folders/executable."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.installation: SkyrimInstallation = SkyrimInstallation()
        self.load_order: list[LoadOrderEntry] = []

    def refresh(self) -> SkyrimInstallation:
        install = discover_skyrim_installation(
            manual_dir=self.config.manual_skyrim_dir or None,
            manual_plugins_txt=self.config.manual_plugins_txt or None,
            manual_loadorder_txt=self.config.manual_loadorder_txt or None,
        )
        self.load_order = []
        if install.detected and install.data_dir is not None:
            headers, disc_errors = discover_plugins(install.data_dir)
            install.warnings.extend(disc_errors)
            self.load_order = resolve_load_order(
                headers=headers,
                plugins_txt_path=install.plugins_txt_path,
                loadorder_txt_path=install.loadorder_txt_path,
                ccc_file_path=install.ccc_file_path,
            )
            active = [e for e in self.load_order if e.active]
            install.total_plugin_count = len(self.load_order)
            install.active_plugin_count = len(active)
            install.light_plugin_count = sum(1 for e in active if e.header.is_light)
            install.full_plugin_count = sum(1 for e in active if not e.header.is_light)

        self.installation = install
        return install

    def open_game_directory(self) -> tuple[bool, str]:
        target = self.installation.install_dir
        if target is None or not target.exists():
            return False, "Game installation directory is not available."
        try:
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(target)])
            return True, str(target)
        except Exception as exc:
            logger.exception("Failed opening game directory")
            return False, str(exc)

    def launch_skyrim(self) -> tuple[bool, str]:
        exe = self.installation.executable_path
        if exe is None or not exe.exists():
            return False, "Skyrim executable not found. Verify installation directory."
        try:
            if sys.platform == "win32":
                os.startfile(str(exe))  # type: ignore[attr-defined]
            else:
                subprocess.Popen([str(exe)], cwd=str(exe.parent))
            return True, f"Launching {exe.name}"
        except Exception as exc:
            logger.exception("Failed launching Skyrim")
            return False, str(exc)
