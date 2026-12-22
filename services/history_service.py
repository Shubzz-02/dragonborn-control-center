"""Execution history query, export, and favourite-command management."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from database.repository import DatabaseRepository


class HistoryService:
    def __init__(self, repository: DatabaseRepository) -> None:
        self.repository = repository

    def search(self, text: str = "", status: str = "All", limit: int = 500) -> list[dict[str, Any]]:
        return self.repository.get_history(search=text, status=status, limit=limit)

    def last_entry(self) -> dict[str, Any] | None:
        return self.repository.get_last_history()

    def clear(self) -> None:
        self.repository.clear_history()

    def export_json(self, output_path: Path) -> int:
        rows = self.repository.get_history(limit=10000)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        return len(rows)

    def export_csv(self, output_path: Path) -> int:
        rows = self.repository.get_history(limit=10000)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = [
            "timestamp",
            "status",
            "dry_run",
            "category",
            "command_type",
            "command_text",
            "item_name",
            "resolved_form_id",
            "quantity",
            "target_game",
            "target_window",
            "error_message",
        ]
        with output_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        return len(rows)

    def add_favourite_command(self, label: str, command_text: str, category: str = "general") -> None:
        self.repository.add_favourite_command(label=label, command_text=command_text, category=category)

    def list_favourite_commands(self) -> list[dict[str, Any]]:
        return self.repository.get_favourite_commands()

    def delete_favourite_command(self, cmd_id: int) -> None:
        self.repository.delete_favourite_command(cmd_id)
