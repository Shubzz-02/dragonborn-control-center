"""Tests for typed CommandBuilder console syntax generation."""

from __future__ import annotations

from commands.command_builder import CommandBuilder
from commands.command_models import (
    AddItemCommand,
    AddPerkCommand,
    AddSpellCommand,
    CenterOnCellCommand,
    ForceWeatherCommand,
    ModActorValueCommand,
    ModDragonSoulsCommand,
    PlaceAtMeCommand,
    RemoveSpellCommand,
    SetActorValueCommand,
    SetGameHourCommand,
    SetGlobalCommand,
    TeachWordCommand,
    ToggleCommand,
    UnlockWordCommand,
)


def test_command_builder_outputs_exact_syntax() -> None:
    b = CommandBuilder()
    assert b.build(AddItemCommand(form_id="FE000801", quantity=10)) == "player.additem FE000801 10"
    assert b.build(SetActorValueCommand(actor_value="health", value=500)) == "player.setav health 500"
    assert b.build(ModActorValueCommand(actor_value="carryweight", delta=250)) == "player.modav carryweight 250"
    assert b.build(AddPerkCommand(form_id="00058F69")) == "player.addperk 00058F69"
    assert b.build(AddSpellCommand(form_id="00012FCD")) == "player.addspell 00012FCD"
    assert b.build(RemoveSpellCommand(form_id="00012FCD")) == "player.removespell 00012FCD"
    assert b.build(TeachWordCommand(form_id="00013E22")) == "player.teachword 00013E22"
    assert b.build(UnlockWordCommand(form_id="00013E22")) == "unlockword 00013E22"
    assert b.build(ModDragonSoulsCommand(delta=5)) == "player.modav dragonsouls 5"
    assert b.build(PlaceAtMeCommand(form_id="0001A690", count=2)) == "player.placeatme 0001A690 2"
    assert b.build(CenterOnCellCommand(editor_id="WhiterunOrigin")) == "coc WhiterunOrigin"
    assert b.build(ForceWeatherCommand(form_id="0000081A")) == "fw 0000081A"
    assert b.build(SetGlobalCommand(name="timescale", value=10)) == "set timescale to 10"
    assert b.build(SetGameHourCommand(hour=14.5)) == "setgamehour 14.5"
    assert b.build(ToggleCommand(toggle_name="tgm")) == "tgm"
