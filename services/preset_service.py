"""Reusable Launch Profiles & character preset service with validation and JSON export/import."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from commands.command_builder import CommandBuilder
from commands.command_models import (
    VALID_TOGGLES,
    BaseCommand,
    MapMarkersCommand,
    ModDragonSoulsCommand,
    RawConsoleCommand,
    SetActorValueCommand,
    SetGameHourCommand,
    SetGlobalCommand,
    SetLevelCommand,
    ToggleCommand,
)
from commands.command_validator import CommandValidator
from commands.script_engine import parse_and_validate_script
from database.repository import DatabaseRepository

# Starter launch profiles seeded once when the presets table is empty.
# Contains ZERO hardcoded item/plugin FormIDs — only Skyrim engine keywords & toggles.
DEFAULT_STARTER_PRESETS: tuple[dict[str, Any], ...] = (
    {
        "name": "Quality of Life",
        "description": "God Mode and expanded Carry Weight (3000) for relaxed play.",
        "category": "profile",
        "payload": {
            "toggles": ["tgm"],
            "attributes": {"carryweight": 3000.0},
            "skills": {},
            "script_lines": [],
        },
    },
    {
        "name": "Explorer Mode",
        "description": "God Mode, Carry Weight 5000, Speed 125%, and all map markers shown.",
        "category": "profile",
        "payload": {
            "toggles": ["tgm"],
            "map_markers": True,
            "attributes": {"carryweight": 5000.0, "speedmult": 125.0},
            "skills": {},
            "script_lines": [],
        },
    },
    {
        "name": "Warrior Setup",
        "description": "Health 500, Stamina 500, Carry Weight 2000, One-Handed / Smithing / Heavy Armour 100.",
        "category": "character",
        "payload": {
            "toggles": [],
            "attributes": {"health": 500.0, "stamina": 500.0, "carryweight": 2000.0},
            "skills": {"onehanded": 100.0, "smithing": 100.0, "heavyarmor": 100.0},
            "script_lines": [],
        },
    },
)


class PresetService:
    """Manages user-editable Launch Profiles & character presets stored in SQLite."""

    def __init__(self, repository: DatabaseRepository) -> None:
        self.repository = repository
        self._builder = CommandBuilder()

    def ensure_starter_presets(self) -> None:
        """Seed starter profiles once if the user has never created any presets yet."""
        if self.repository.get_meta("starter_presets_seeded") == "1":
            return
        if not self.repository.get_presets():
            for preset in DEFAULT_STARTER_PRESETS:
                self.repository.save_preset(
                    name=preset["name"],
                    payload=copy.deepcopy(preset["payload"]),
                    description=preset["description"],
                    category=preset["category"],
                )
        self.repository.set_meta_many({"starter_presets_seeded": "1"})

    def list_presets(self) -> list[dict[str, Any]]:
        self.ensure_starter_presets()
        return self.repository.get_presets()

    def get_preset(self, name: str) -> dict[str, Any] | None:
        target = name.strip().lower()
        if not target:
            return None
        for p in self.list_presets():
            if str(p["name"]).strip().lower() == target:
                return p
        return None

    def save_preset(
        self,
        name: str,
        attributes: dict[str, float],
        skills: dict[str, float],
        description: str = "",
        level: int | None = None,
        toggles: list[str] | None = None,
        map_markers: bool | None = None,
        dragon_souls: int | None = None,
        timescale: float | None = None,
        game_hour: float | None = None,
        script_lines: list[str] | None = None,
        category: str = "profile",
    ) -> None:
        payload: dict[str, Any] = {
            "attributes": {k: float(v) for k, v in attributes.items()},
            "skills": {k: float(v) for k, v in skills.items()},
        }
        if level is not None:
            payload["level"] = int(level)
        if toggles:
            clean_toggles = []
            seen: set[str] = set()
            for t in toggles:
                tl = str(t).strip().lower()
                if tl in VALID_TOGGLES and tl not in seen:
                    seen.add(tl)
                    clean_toggles.append(tl)
            if clean_toggles:
                payload["toggles"] = clean_toggles
        if map_markers is not None:
            payload["map_markers"] = bool(map_markers)
        if dragon_souls is not None and int(dragon_souls) != 0:
            payload["dragon_souls"] = int(dragon_souls)
        if timescale is not None:
            payload["timescale"] = float(timescale)
        if game_hour is not None:
            payload["game_hour"] = float(game_hour)
        if script_lines:
            cleaned_lines = [ln.strip() for ln in script_lines if ln.strip()]
            if cleaned_lines:
                payload["script_lines"] = cleaned_lines

        self.repository.save_preset(
            name=name.strip(),
            payload=payload,
            description=description.strip(),
            category=category,
        )

    def save_raw_preset(
        self,
        name: str,
        payload: dict[str, Any],
        description: str = "",
        category: str = "profile",
    ) -> None:
        self.repository.save_preset(
            name=name.strip(),
            payload=copy.deepcopy(payload),
            description=description.strip(),
            category=category,
        )

    def duplicate_preset(self, source_name: str, new_name: str) -> bool:
        src = self.get_preset(source_name)
        if src is None or not new_name.strip():
            return False
        self.save_raw_preset(
            name=new_name.strip(),
            payload=src.get("payload", {}),
            description=src.get("description", ""),
            category=src.get("category", "profile"),
        )
        return True

    def delete_preset(self, name: str) -> None:
        self.repository.delete_preset(name)

    def export_preset(self, preset: dict[str, Any], output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        export_doc = {
            "name": preset["name"],
            "description": preset.get("description", ""),
            "category": preset.get("category", "profile"),
            "payload": preset.get("payload", {}),
        }
        output_path.write_text(json.dumps(export_doc, indent=2), encoding="utf-8")

    def import_preset(self, input_path: Path) -> str:
        doc = json.loads(input_path.read_text(encoding="utf-8"))
        name = str(doc.get("name") or input_path.stem).strip()
        payload = doc.get("payload")
        if not isinstance(payload, dict):
            raise ValueError("Invalid preset JSON: missing 'payload' object.")
        self.repository.save_preset(
            name=name,
            payload=payload,
            description=str(doc.get("description", "")),
            category=str(doc.get("category", "profile")),
        )
        return name

    def validate_script_lines(
        self,
        lines: list[str],
        validator: CommandValidator | None = None,
    ) -> tuple[list[RawConsoleCommand], list[str]]:
        """Validate custom script lines against the allowlist; return (valid_commands, error_messages)."""
        if not lines:
            return [], []
        val = validator or CommandValidator()
        parsed = parse_and_validate_script("\n".join(lines), val)
        commands: list[RawConsoleCommand] = []
        errors: list[str] = []
        for entry in parsed:
            if entry.is_blank or entry.is_comment:
                continue
            if not entry.valid:
                errors.append(f"Line {entry.line_number}: {' '.join(entry.errors)}")
            else:
                commands.append(entry.to_command())
        return commands, errors

    def build_commands(
        self,
        preset: dict[str, Any],
        validator: CommandValidator | None = None,
    ) -> list[BaseCommand]:
        """Build typed, ordered commands for a Launch Profile / character preset."""
        payload = preset.get("payload", {})
        pname = str(preset.get("name", "Preset"))
        commands: list[BaseCommand] = []

        # 1. Toggles (e.g., God Mode, Collision, Free Cam)
        for toggle in payload.get("toggles") or []:
            t = str(toggle).strip().lower()
            if t in VALID_TOGGLES:
                commands.append(
                    ToggleCommand(
                        toggle_name=t,
                        item_name=f"{pname}: {t}",
                        category="preset",
                    )
                )

        # 2. Map markers
        if "map_markers" in payload and payload["map_markers"] is not None:
            show = bool(payload["map_markers"])
            commands.append(
                MapMarkersCommand(
                    show_all=show,
                    item_name=f"{pname}: {'Show' if show else 'Hide'} Map Markers",
                    category="preset",
                )
            )

        # 3. Level
        if payload.get("level"):
            commands.append(
                SetLevelCommand(
                    level=int(payload["level"]),
                    item_name=f"{pname}: Level",
                    category="preset",
                )
            )

        # 4. Attributes
        for av, val in (payload.get("attributes") or {}).items():
            commands.append(
                SetActorValueCommand(
                    actor_value=str(av),
                    value=float(val),
                    item_name=f"{pname}: {av}",
                    category="preset",
                )
            )

        # 5. Skills
        for skill, val in (payload.get("skills") or {}).items():
            commands.append(
                SetActorValueCommand(
                    actor_value=str(skill),
                    value=float(val),
                    item_name=f"{pname}: {skill}",
                    category="preset",
                )
            )

        # 6. Dragon Souls
        if payload.get("dragon_souls"):
            commands.append(
                ModDragonSoulsCommand(
                    delta=int(payload["dragon_souls"]),
                    item_name=f"{pname}: Dragon Souls",
                    category="preset",
                )
            )

        # 7. World timescale & game hour
        if payload.get("timescale") is not None:
            commands.append(
                SetGlobalCommand(
                    name="timescale",
                    value=float(payload["timescale"]),
                    item_name=f"{pname}: Timescale",
                    category="preset",
                )
            )
        if payload.get("game_hour") is not None:
            commands.append(
                SetGameHourCommand(
                    hour=float(payload["game_hour"]),
                    item_name=f"{pname}: Game Hour",
                    category="preset",
                )
            )

        # 8. Extra allowlisted console script lines
        script_lines = payload.get("script_lines") or []
        if script_lines:
            val = validator or CommandValidator()
            valid_raw, _errors = self.validate_script_lines(list(script_lines), validator=val)
            commands.extend(valid_raw)

        return commands

    def preview_command_lines(
        self,
        preset: dict[str, Any],
        validator: CommandValidator | None = None,
    ) -> list[str]:
        cmds = self.build_commands(preset, validator=validator)
        return [self._builder.build(c) for c in cmds]
