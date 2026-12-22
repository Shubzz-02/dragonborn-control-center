"""Tests for full-plugin, ESL/light-plugin, MAST remapping, and override FormID resolution."""

from __future__ import annotations

from pathlib import Path

from discovery.load_order import resolve_load_order
from discovery.plugin_discovery import FLAG_LIGHT, FLAG_MASTER, discover_plugins
from parser.formid_resolver import FormIdResolver
from parser.models import RawRecord
from parser.record_normalizer import normalize_records
from services.mock_data_service import build_plugin_bytes


def test_full_and_light_formid_resolution(tmp_path: Path) -> None:
    data = tmp_path / "Data"
    data.mkdir()
    (data / "Skyrim.esm").write_bytes(build_plugin_bytes([], flags=FLAG_MASTER))
    (data / "Addon.esm").write_bytes(build_plugin_bytes([], masters=["Skyrim.esm"], flags=FLAG_MASTER))
    (data / "ccTest.esl").write_bytes(
        build_plugin_bytes([], masters=["Skyrim.esm"], flags=FLAG_MASTER | FLAG_LIGHT)
    )
    (data / "Patch.esp").write_bytes(
        build_plugin_bytes([], masters=["Skyrim.esm", "ccTest.esl"], flags=0)
    )

    headers, _ = discover_plugins(data)
    plugins_txt = tmp_path / "plugins.txt"
    plugins_txt.write_text("*Addon.esm\n*ccTest.esl\n*Patch.esp\n", encoding="utf-8")
    lo = resolve_load_order(headers, plugins_txt_path=plugins_txt)
    resolver = FormIdResolver(lo)

    # Full master Addon.esm is at slot 01
    r1 = resolver.resolve("Addon.esm", 0x01001234)
    assert r1.resolved is True
    assert r1.resolved_form_id == "01001234"

    # Light plugin ccTest.esl is at FE000
    r2 = resolver.resolve("ccTest.esl", 0x0100080A)
    assert r2.resolved is True
    assert r2.resolved_form_id == "FE00080A"
    assert r2.owning_plugin == "ccTest.esl"

    # Patch.esp references ccTest.esl via its master slot 01
    r3 = resolver.resolve("Patch.esp", 0x0100080A)
    assert r3.resolved is True
    assert r3.resolved_form_id == "FE00080A"
    assert r3.owning_plugin == "ccTest.esl"

    # Patch.esp's own new record (master slot 02 >= len(masters)) maps to Patch.esp's full slot (02)
    r4 = resolver.resolve("Patch.esp", 0x0200ABCD)
    assert r4.resolved is True
    assert r4.resolved_form_id == "0200ABCD"

    # Out-of-range ObjectID inside an ESL must be reported unresolved!
    r_bad = resolver.resolve("ccTest.esl", 0x01005000)
    assert r_bad.resolved is False
    assert r_bad.resolved_form_id == ""
    assert "12-bit" in r_bad.note


def test_duplicate_override_winning_plugin(tmp_path: Path) -> None:
    data = tmp_path / "Data"
    data.mkdir()
    (data / "Core.esm").write_bytes(build_plugin_bytes([], flags=FLAG_MASTER))
    (data / "Override.esp").write_bytes(build_plugin_bytes([], masters=["Core.esm"]))

    headers, _ = discover_plugins(data)
    plugins_txt = tmp_path / "plugins.txt"
    plugins_txt.write_text("*Core.esm\n*Override.esp\n", encoding="utf-8")
    lo = resolve_load_order(headers, plugins_txt_path=plugins_txt)
    resolver = FormIdResolver(lo)

    base_rec = RawRecord(
        signature="WEAP",
        raw_form_id=0x00001234,
        flags=0,
        form_version=44,
        source_plugin="Core.esm",
        editor_id="TestSword",
        full_name="Test Sword",
        fields={"damage": 10, "anim_type": 1},
    )
    override_rec = RawRecord(
        signature="WEAP",
        raw_form_id=0x00001234,
        flags=0,
        form_version=44,
        source_plugin="Override.esp",
        editor_id="TestSword",
        full_name="",  # left blank in override; must preserve base display name
        fields={"damage": 22, "anim_type": 1},
    )

    normalized = normalize_records(
        [(lo[0], [base_rec]), (lo[1], [override_rec])],
        resolver,
    )
    assert len(normalized) == 1
    assert normalized[0].damage == 22
    assert normalized[0].display_name == "Test Sword"
    assert normalized[0].source_plugin == "Core.esm"
    assert normalized[0].winning_plugin == "Override.esp"
