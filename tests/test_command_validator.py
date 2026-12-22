"""Tests for CommandValidator safety checks, quantity bounds, and script allowlisting."""

from __future__ import annotations

from commands.command_models import (
    AddItemCommand,
    CenterOnCellCommand,
    PlaceAtMeCommand,
    SetActorValueCommand,
)
from commands.command_validator import CommandValidator
from commands.script_engine import parse_and_validate_script


def test_quantity_and_record_type_validation() -> None:
    v = CommandValidator(max_quantity=1000)

    assert v.validate(AddItemCommand(form_id="00012EB7", quantity=1)).valid is True
    assert v.validate(AddItemCommand(form_id="00012EB7", quantity=0)).valid is False
    assert v.validate(AddItemCommand(form_id="00012EB7", quantity=-5)).valid is False
    assert v.validate(AddItemCommand(form_id="00012EB7", quantity=5000)).valid is False
    assert v.validate(AddItemCommand(form_id="00000000", quantity=1)).valid is False
    assert v.validate(AddItemCommand(form_id="NOT_HEX", quantity=1)).valid is False
    assert v.validate(AddItemCommand(form_id="", quantity=1)).valid is False
    # Wrong record type for additem
    assert v.validate(AddItemCommand(form_id="0001A690", quantity=1, expected_record_type="NPC_")).valid is False


def test_injection_and_allowlist_rejection() -> None:
    v = CommandValidator()

    assert v.validate_raw_line("player.additem 00012EB7 1; powershell calc").valid is False
    assert v.validate_raw_line("player.additem 00012EB7 1 && whoami").valid is False
    assert v.validate_raw_line("cmd /c dir").valid is False
    assert v.validate_raw_line("powershell -Command Get-Date").valid is False
    assert v.validate_raw_line("player.additem 00012EB7 1\ntgm").valid is False
    assert v.validate_raw_line("killall").valid is False  # not in default allowlist
    assert v.validate(CenterOnCellCommand(editor_id="Bad Cell;Name")).valid is False
    assert v.validate(SetActorValueCommand(actor_value="bogus_stat", value=100)).valid is False
    assert v.validate(PlaceAtMeCommand(form_id="0001A690", count=50)).valid is False

    script = """
    # Comment line
    ; Batch comment line
    player.setav health 500
    tgm
    player.placeatme 0001A690 1
    """
    parsed = parse_and_validate_script(script, v)
    cmds = [p for p in parsed if not p.is_blank and not p.is_comment]
    assert len(cmds) == 3
    assert all(c.valid for c in cmds)
    assert cmds[2].requires_confirmation is True
