"""Data models for Steam/Skyrim installation and load-order discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class PluginHeaderInfo:
    """Metadata read directly from a plugin file's TES4 header."""

    filename: str
    path: Path
    file_size: int
    mtime_ns: int
    flags: int
    form_version: int
    author: str
    description: str
    masters: tuple[str, ...]
    record_count: int
    is_master_flagged: bool
    is_light_flagged: bool
    is_localized: bool
    extension: str
    is_creation_club_prefix: bool

    @property
    def is_light(self) -> bool:
        """True if plugin is loaded into the FE light-plugin slot."""
        return self.extension == ".esl" or self.is_light_flagged

    @property
    def is_master(self) -> bool:
        """True if Skyrim treats this plugin as a master (ESM/ESL/.esm/.esl)."""
        return self.extension in {".esm", ".esl"} or self.is_master_flagged

    @property
    def plugin_type(self) -> str:
        if self.extension == ".esl":
            return "ESL"
        if self.is_light_flagged and self.is_master_flagged:
            return "ESM+ESL"
        if self.is_light_flagged:
            return "ESP-FE"
        if self.extension == ".esm" or self.is_master_flagged:
            return "ESM"
        return "ESP"


@dataclass(frozen=True)
class LoadOrderEntry:
    """A plugin resolved into the game's active load order."""

    header: PluginHeaderInfo
    active: bool
    load_order_index: int  # Sequential index across all active plugins
    full_index: int | None  # 0x00..0xFD for full plugins, None for light/inactive
    light_index: int | None  # 0x000..0xFFF for light plugins, None for full/inactive
    source: str  # e.g., "implicit", "ccc", "plugins.txt", "loadorder.txt", "discovered"
    missing_masters: tuple[str, ...] = ()

    @property
    def prefix_display(self) -> str:
        if not self.active:
            return "--"
        if self.light_index is not None:
            return f"FE{self.light_index:03X}"
        if self.full_index is not None:
            return f"{self.full_index:02X}"
        return "??"


@dataclass
class SkyrimInstallation:
    """Discovered Skyrim Special / Anniversary Edition installation state."""

    detected: bool = False
    install_dir: Path | None = None
    data_dir: Path | None = None
    executable_path: Path | None = None
    executable_version: str = ""
    steam_path: Path | None = None
    steam_library_paths: list[Path] = field(default_factory=list)
    plugins_txt_path: Path | None = None
    loadorder_txt_path: Path | None = None
    ccc_file_path: Path | None = None
    detection_source: str = ""  # "steam_registry", "manual", "common_path", "none"
    anniversary_content_detected: bool = False
    creation_club_plugins: list[str] = field(default_factory=list)
    active_plugin_count: int = 0
    total_plugin_count: int = 0
    light_plugin_count: int = 0
    full_plugin_count: int = 0
    warnings: list[str] = field(default_factory=list)
