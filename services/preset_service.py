"""Reusable character/command preset service with JSON export/import."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from commands.command_models import BaseCommand, SetActorValueCommand, SetLevelCommand
from database.repository import DatabaseRepository


class PresetService:
    """Manages user-editable presets stored in SQLite and exportable as JSON."""

    def __init__(self, repository: DatabaseRepository) -> None:
        self.repository = repository

    def list_presets(self) -> list[dict[str, Any]]:
        return self.repository.get_presets()

    def save_preset(
        self,
        name: str,
        attributes: dict[str, float],
        skills: dict[str, float],
        description: str = "",
        level: int | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "attributes": {k: float(v) for k, v in attributes.items()},
            "skills": {k: float(v) for k, v in skills.items()},
        }
        if level is not None:
            payload["level"] = int(level)
        self.repository.save_preset(name=name.strip(), payload=payload, description=description.strip(), category="character")

    def delete_preset(self, name: str) -> None:
        self.repository.delete_preset(name)

    def export_preset(self, preset: dict[str, Any], output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        export_doc = {
            "name": preset["name"],
            "description": preset.get("description", ""),
            "category": preset.get("category", "character"),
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
            category=str(doc.get("category", "character")),
        )
        return name

    def build_commands(self, preset: dict[str, Any]) -> list[BaseCommand]:
        payload = preset.get("payload", {})
        commands: list[BaseCommand] = []
        if "level" in payload and payload["level"]:
            commands.append(
                SetLevelCommand(
                    level=int(payload["level"]),
                    item_name=f"Preset '{preset['name']}' Level",
                )
            )
        for av, val in (payload.get("attributes") or {}).items():
            commands.append(
                SetActorValueCommand(
                    actor_value=str(av),
                    value=float(val),
                    item_name=f"Preset '{preset['name']}' {av}",
                    category="character",
                )
            )
        for skill, val in (payload.get("skills") or {}).items():
            commands.append(
                SetActorValueCommand(
                    actor_value=str(skill),
                    value=float(val),
                    item_name=f"Preset '{preset['name']}' {skill}",
                    category="skills",
                )
            )
        return commands
