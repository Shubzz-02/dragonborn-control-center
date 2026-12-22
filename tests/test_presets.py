"""Tests for Launch Profiles / Presets service, starter profiles, validation, and JSON round-trip."""

from __future__ import annotations

from pathlib import Path

from commands.command_validator import CommandValidator
from database.repository import DatabaseRepository
from services.preset_service import PresetService


def test_starter_profiles_seeded_once(tmp_path: Path) -> None:
    repo = DatabaseRepository(tmp_path / "presets.db")
    svc = PresetService(repo)

    presets = svc.list_presets()
    names = [p["name"] for p in presets]
    assert "Quality of Life" in names
    assert "Explorer Mode" in names
    assert "Warrior Setup" in names

    qol = svc.get_preset("Quality of Life")
    assert qol is not None
    preview = svc.preview_command_lines(qol)
    assert "tgm" in preview
    assert "player.setav carryweight 3000" in preview

    # Deleting all presets must NOT re-seed starter presets on next list_presets()
    for n in names:
        svc.delete_preset(n)
    assert svc.list_presets() == []
    repo.close()


def test_full_profile_build_script_validation_and_roundtrip(tmp_path: Path) -> None:
    repo = DatabaseRepository(tmp_path / "presets2.db")
    svc = PresetService(repo)
    validator = CommandValidator()

    # Unsafe script lines must be rejected by validator
    valid_cmds, errs = svc.validate_script_lines(
        ["# comment", "player.setav health 600", "powershell calc", "tgm && whoami"],
        validator=validator,
    )
    assert len(valid_cmds) == 1
    assert len(errs) == 2

    svc.save_preset(
        name="My Launch Profile",
        description="God mode, carry weight, timescale, and custom script",
        attributes={"carryweight": 4000, "stamina": 400},
        skills={"smithing": 100},
        level=25,
        toggles=["tgm"],
        map_markers=True,
        dragon_souls=10,
        timescale=10.0,
        game_hour=9.5,
        script_lines=["# extra tweak", "player.modav magicka 200"],
    )

    p = svc.get_preset("My Launch Profile")
    assert p is not None
    lines = svc.preview_command_lines(p, validator=validator)
    assert lines == [
        "tgm",
        "tmm 1",
        "player.setlevel 25",
        "player.setav carryweight 4000",
        "player.setav stamina 400",
        "player.setav smithing 100",
        "player.modav dragonsouls 10",
        "set timescale to 10",
        "setgamehour 9.5",
        "player.modav magicka 200",
    ]

    # Duplicate & export/import round-trip
    assert svc.duplicate_preset("My Launch Profile", "Cloned Profile") is True
    export_path = tmp_path / "profile.json"
    svc.export_preset(p, export_path)
    svc.delete_preset("My Launch Profile")
    imported_name = svc.import_preset(export_path)
    assert imported_name == "My Launch Profile"
    assert svc.preview_command_lines(svc.get_preset(imported_name) or {}, validator=validator) == lines
    repo.close()
