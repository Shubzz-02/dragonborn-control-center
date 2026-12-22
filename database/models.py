"""SQLite query result models and summary DTOs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SearchQuery:
    """Generic data-driven search query used across all item browser views."""

    text: str = ""
    record_types: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    subcategories: list[str] = field(default_factory=list)
    source_plugin: str = ""
    effect_text: str = ""
    resolved_only: bool = False
    favourites_only: bool = False
    sort_by: str = "display_name"  # display_name, resolved_form_id, damage, armor_rating, weight, value
    sort_desc: bool = False
    limit: int = 200
    offset: int = 0


@dataclass
class RecordRow:
    """Record row hydrated from SQLite for UI display and command building."""

    id: int
    resolved_form_id: str
    original_form_id: str
    record_type: str
    category: str
    subcategory: str
    display_name: str
    editor_id: str
    source_plugin: str
    winning_plugin: str
    plugin_type: str
    load_order_prefix: str
    load_order_index: int
    resolved: bool
    resolution_note: str
    description: str
    damage: float | None
    armor_rating: float | None
    weight: float | None
    value: int | None
    speed: float | None
    reach: float | None
    crit_damage: int | None
    spell_cost: int | None
    actor_level: int | None
    metadata: dict[str, Any] = field(default_factory=dict)
    effects: list[dict[str, Any]] = field(default_factory=list)
    is_favourite: bool = False


@dataclass
class IndexSummary:
    """Outcome report for an indexing run."""

    success: bool
    mode: str  # "full", "incremental", "up_to_date"
    plugins_total: int = 0
    plugins_active: int = 0
    plugins_parsed: int = 0
    plugins_failed: int = 0
    records_indexed: int = 0
    unresolved_records: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0
    load_order_hash: str = ""
