"""Tests for overlay record-type-aware command mapping and hotkey presets."""

from __future__ import annotations

from commands.command_models import (
    AddItemCommand,
    AddPerkCommand,
    AddSpellCommand,
    CenterOnCellCommand,
    ForceWeatherCommand,
    PlaceAtMeCommand,
    TeachWordCommand,
    UnlockWordCommand,
)
from commands.hotkey_manager import OVERLAY_HOTKEY_PRESETS
from database.models import RecordRow
from ui.overlay_window import build_commands_for_record


def _rec(rtype: str, fid: str = "00012345", edid: str = "TestEdid", meta: dict | None = None) -> RecordRow:
    return RecordRow(
        id=1,
        resolved_form_id=fid,
        original_form_id=fid,
        record_type=rtype,
        category=rtype.lower(),
        subcategory="",
        display_name="Test Record",
        editor_id=edid,
        source_plugin="Test.esm",
        winning_plugin="Test.esm",
        plugin_type="ESM",
        load_order_prefix="00",
        load_order_index=0,
        resolved=True,
        resolution_note="",
        description="",
        damage=None,
        armor_rating=None,
        weight=None,
        value=None,
        speed=None,
        reach=None,
        crit_damage=None,
        spell_cost=None,
        actor_level=None,
        metadata=meta or {},
    )


def test_overlay_hotkey_presets_include_f8() -> None:
    labels = {lbl for lbl, _ in OVERLAY_HOTKEY_PRESETS}
    assert "F8" in labels


def test_build_commands_for_record_respects_type() -> None:
    assert isinstance(build_commands_for_record(_rec("WEAP"), quantity=3)[0], AddItemCommand)
    assert isinstance(build_commands_for_record(_rec("SPEL"))[0], AddSpellCommand)
    assert isinstance(build_commands_for_record(_rec("PERK"))[0], AddPerkCommand)
    assert isinstance(build_commands_for_record(_rec("CELL", edid="TestCell"))[0], CenterOnCellCommand)
    assert isinstance(build_commands_for_record(_rec("WTHR"))[0], ForceWeatherCommand)
    assert isinstance(build_commands_for_record(_rec("NPC_"), quantity=2)[0], PlaceAtMeCommand)
    woop = build_commands_for_record(_rec("WOOP"))
    assert isinstance(woop[0], TeachWordCommand) and isinstance(woop[1], UnlockWordCommand)
