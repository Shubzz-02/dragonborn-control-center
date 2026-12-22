"""Parser data models for raw and normalized Bethesda plugin records."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RawSubrecord:
    signature: str
    data: bytes


@dataclass
class RawRecord:
    """Record extracted from a plugin before FormID/string normalization."""

    signature: str
    raw_form_id: int
    flags: int
    form_version: int
    source_plugin: str
    editor_id: str = ""
    full_name: str = ""
    full_name_id: int | None = None
    description: str = ""
    description_id: int | None = None
    is_deleted: bool = False
    fields: dict[str, Any] = field(default_factory=dict)
    effects: list[dict[str, Any]] = field(default_factory=list)
    keyword_raw_ids: list[int] = field(default_factory=list)


@dataclass
class ResolvedEffect:
    effect_form_id: str
    effect_name: str
    magnitude: float
    area: int
    duration: int
    resolved: bool = True


@dataclass
class NormalizedRecord:
    """Fully resolved, normalized game record ready for SQLite indexing."""

    resolved_form_id: str  # 8-char uppercase hex (e.g. "00012EB7", "FE001802") or ""
    original_form_id: str  # 8-char uppercase hex as stored inside source plugin
    record_type: str       # e.g. "WEAP", "ARMO", "AMMO", "INGR", "ALCH", "SPEL", "PERK", "NPC_", "CELL", "WTHR"
    category: str          # e.g. "sword", "bow", "arrow", "helmet", "potion", "ingredient", "spell"
    subcategory: str       # e.g. "heavy", "light", "clothing", "poison", "food", ""
    display_name: str
    editor_id: str
    source_plugin: str
    winning_plugin: str
    plugin_type: str
    load_order_prefix: str
    load_order_index: int
    resolved: bool
    resolution_note: str = ""
    description: str = ""
    damage: float | None = None
    armor_rating: float | None = None
    weight: float | None = None
    value: int | None = None
    speed: float | None = None
    reach: float | None = None
    crit_damage: int | None = None
    spell_cost: int | None = None
    actor_level: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    effects: list[ResolvedEffect] = field(default_factory=list)


@dataclass
class PluginParseResult:
    """Output of parsing a single plugin file."""

    plugin_name: str
    backend: str
    records: list[RawRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    strings_source: str = ""  # "inline", "loose", "bsa", "missing", ""
    deleted_count: int = 0
