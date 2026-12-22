"""Shared data-driven SQLite search service used by all browser pages."""

from __future__ import annotations

from database.models import RecordRow, SearchQuery
from database.repository import DatabaseRepository


class ItemSearchService:
    """Thin facade over DatabaseRepository for shared item browsing & dynamic grouping."""

    def __init__(self, repository: DatabaseRepository) -> None:
        self.repository = repository

    def search(self, query: SearchQuery) -> tuple[list[RecordRow], int]:
        return self.repository.search_records(query)

    def list_plugins(self) -> list[str]:
        return self.repository.get_distinct_plugins()

    def get_armour_sets(self) -> dict[str, list[RecordRow]]:
        return self.repository.get_armour_sets()

    def get_alchemy_effects(self) -> list[str]:
        return self.repository.get_alchemy_effects()

    def find_ingredient_combos(self, effect_name: str) -> list[tuple[RecordRow, RecordRow, str]]:
        return self.repository.find_ingredient_combinations(effect_name)

    def toggle_favourite(self, record: RecordRow) -> bool:
        return self.repository.toggle_favourite(record)

    def get_recent_items(self, limit: int = 25) -> list[dict]:
        return self.repository.get_recent_items(limit=limit)

    def record_type_counts(self) -> dict[str, int]:
        return self.repository.get_record_type_counts()
