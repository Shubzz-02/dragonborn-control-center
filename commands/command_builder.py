"""Converts typed command objects into valid Skyrim developer-console syntax."""

from __future__ import annotations

from commands.command_models import (
    AddItemCommand,
    AddPerkCommand,
    AddSpellCommand,
    BaseCommand,
    CenterOnCellCommand,
    EquipItemCommand,
    ForceActorValueCommand,
    ForceWeatherCommand,
    MapMarkersCommand,
    ModActorValueCommand,
    ModDragonSoulsCommand,
    PlaceAtMeCommand,
    PlayerMoveToCommand,
    RawConsoleCommand,
    RemoveItemCommand,
    RemovePerkCommand,
    RemoveSpellCommand,
    SetActorValueCommand,
    SetGameHourCommand,
    SetGlobalCommand,
    SetLevelCommand,
    TeachWordCommand,
    ToggleCommand,
    UnlockWordCommand,
)


def _fmt_num(val: float) -> str:
    if float(val).is_integer():
        return str(int(val))
    return f"{val:.2f}".rstrip("0").rstrip(".")


def _fmt_fid(fid: str) -> str:
    return fid.strip().upper().lstrip("0X") if fid.strip().lower().startswith("0x") else fid.strip().upper()


class CommandBuilder:
    """Pure, deterministic builder mapping typed commands -> Skyrim console syntax."""

    def build(self, cmd: BaseCommand) -> str:
        if isinstance(cmd, AddItemCommand):
            return f"player.additem {_fmt_fid(cmd.form_id)} {int(cmd.quantity)}"
        if isinstance(cmd, EquipItemCommand):
            return f"player.equipitem {_fmt_fid(cmd.form_id)}"
        if isinstance(cmd, RemoveItemCommand):
            return f"player.removeitem {_fmt_fid(cmd.form_id)} {int(cmd.quantity)}"
        if isinstance(cmd, SetActorValueCommand):
            return f"player.setav {cmd.actor_value.strip().lower()} {_fmt_num(cmd.value)}"
        if isinstance(cmd, ModActorValueCommand):
            return f"player.modav {cmd.actor_value.strip().lower()} {_fmt_num(cmd.delta)}"
        if isinstance(cmd, ForceActorValueCommand):
            return f"player.forceav {cmd.actor_value.strip().lower()} {_fmt_num(cmd.value)}"
        if isinstance(cmd, AddPerkCommand):
            return f"player.addperk {_fmt_fid(cmd.form_id)}"
        if isinstance(cmd, RemovePerkCommand):
            return f"player.removeperk {_fmt_fid(cmd.form_id)}"
        if isinstance(cmd, AddSpellCommand):
            return f"player.addspell {_fmt_fid(cmd.form_id)}"
        if isinstance(cmd, RemoveSpellCommand):
            return f"player.removespell {_fmt_fid(cmd.form_id)}"
        if isinstance(cmd, TeachWordCommand):
            return f"player.teachword {_fmt_fid(cmd.form_id)}"
        if isinstance(cmd, UnlockWordCommand):
            return f"unlockword {_fmt_fid(cmd.form_id)}"
        if isinstance(cmd, ModDragonSoulsCommand):
            return f"player.modav dragonsouls {int(cmd.delta)}"
        if isinstance(cmd, PlaceAtMeCommand):
            return f"player.placeatme {_fmt_fid(cmd.form_id)} {int(cmd.count)}"
        if isinstance(cmd, PlayerMoveToCommand):
            return f"player.moveto {_fmt_fid(cmd.reference_id)}"
        if isinstance(cmd, CenterOnCellCommand):
            return f"coc {cmd.editor_id.strip()}"
        if isinstance(cmd, ForceWeatherCommand):
            return f"fw {_fmt_fid(cmd.form_id)}"
        if isinstance(cmd, SetGlobalCommand):
            return f"set {cmd.name.strip()} to {_fmt_num(cmd.value)}"
        if isinstance(cmd, SetGameHourCommand):
            return f"setgamehour {_fmt_num(cmd.hour)}"
        if isinstance(cmd, ToggleCommand):
            return cmd.toggle_name.strip().lower()
        if isinstance(cmd, MapMarkersCommand):
            return "tmm 1" if cmd.show_all else "tmm 0"
        if isinstance(cmd, SetLevelCommand):
            return f"player.setlevel {int(cmd.level)}"
        if isinstance(cmd, RawConsoleCommand):
            return cmd.command_text.strip()
        raise TypeError(f"Unsupported command type: {type(cmd).__name__}")
