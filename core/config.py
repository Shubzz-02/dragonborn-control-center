"""JSON-backed user configuration."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from core.paths import get_config_path

logger = logging.getLogger(__name__)

DEFAULT_ALLOWLISTED_COMMANDS = [
    "player.additem",
    "player.equipitem",
    "player.removeitem",
    "player.addspell",
    "player.removespell",
    "player.addperk",
    "player.removeperk",
    "player.teachword",
    "unlockword",
    "player.setav",
    "player.modav",
    "player.forceav",
    "player.placeatme",
    "player.moveto",
    "moveto",
    "coc",
    "fw",
    "sw",
    "set",
    "tgm",
    "tcl",
    "tfc",
    "tm",
    "tmm",
    "tai",
    "tcai",
    "setgamehour",
    "showracemenu",
    "advskill",
    "incpcs",
    "player.setlevel",
]

DEFAULT_ACTOR_VALUE_RESETS = {
    "health": 100.0,
    "magicka": 100.0,
    "stamina": 100.0,
    "carryweight": 300.0,
    "speedmult": 100.0,
}

DEFAULT_SKILL_RESET = 15.0


@dataclass
class AppConfig:
    """User preferences persisted to JSON in AppData."""

    # Game discovery overrides
    manual_skyrim_dir: str = ""
    manual_plugins_txt: str = ""
    manual_loadorder_txt: str = ""
    manual_saves_dir: str = ""
    language: str = "English"
    mock_mode: bool = False

    # Parser settings
    parser_backend: str = "auto"  # "auto", "bethkit", "pure_python"

    # Console automation
    console_key: str = "`"
    console_key_vk: int = 0xC0  # VK_OEM_3 (US tilde/grave)
    use_scan_code: bool = True
    console_scan_code: int = 0x29  # DirectInput scan code for grave/tilde
    console_open_delay_ms: int = 350
    command_type_delay_ms: int = 50
    command_submit_delay_ms: int = 200
    between_commands_delay_ms: int = 180
    console_close_after_send: bool = True
    input_method: str = "scancode"  # "scancode" (vanilla Skyrim recommended), "unicode", or "clipboard"
    dry_run: bool = False
    confirm_multi_command: bool = True
    require_foreground_focus: bool = True
    target_window_title_filter: str = "Skyrim"
    target_process_names: list[str] = field(
        default_factory=lambda: ["SkyrimSE.exe", "SkyrimAE.exe", "Skyrim.exe"]
    )

    # Validation
    max_quantity: int = 100000
    allowlisted_commands: list[str] = field(
        default_factory=lambda: list(DEFAULT_ALLOWLISTED_COMMANDS)
    )
    confirm_advanced_commands: bool = True

    # Character configurable defaults
    actor_value_resets: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_ACTOR_VALUE_RESETS)
    )
    skill_reset_value: float = DEFAULT_SKILL_RESET

    # UI preferences
    last_page_index: int = 0
    results_per_page: int = 200
    window_width: int = 1360
    window_height: int = 860

    # In-game overlay preferences (external topmost window; works in Borderless/Windowed mode)
    overlay_enabled: bool = True
    overlay_hotkey_label: str = "F8"
    overlay_hotkey_vk: int = 0x77  # VK_F8
    overlay_opacity: int = 92      # 50..100%
    overlay_auto_hide: bool = True

    # Launch profile / startup preset preferences
    startup_preset_name: str = ""
    auto_run_startup_preset: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        valid_fields = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


class ConfigManager:
    """Load, update, and persist AppConfig safely."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_config_path()
        self.config = self.load()

    def load(self) -> AppConfig:
        if not self.path.exists():
            return AppConfig()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return AppConfig.from_dict(raw)
        except Exception as exc:
            logger.warning("Failed to load config from %s: %s", self.path, exc)
        return AppConfig()

    def save(self, config: AppConfig | None = None) -> None:
        if config is not None:
            self.config = config
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(self.config.to_dict(), indent=2, sort_keys=False),
            encoding="utf-8",
        )
        tmp_path.replace(self.path)

    def reset_defaults(self) -> AppConfig:
        self.config = AppConfig()
        self.save()
        return self.config
