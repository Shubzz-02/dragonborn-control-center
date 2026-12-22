"""Strict command validation, record-type safety, and script allowlist enforcement."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from commands.command_models import (
    ADVANCED_SCRIPT_COMMANDS,
    VALID_ACTOR_VALUES,
    VALID_TOGGLES,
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
from core.config import DEFAULT_ALLOWLISTED_COMMANDS

_HEX_FORMID_RE = re.compile(r"^[0-9A-Fa-f]{1,8}$")
_EDID_RE = re.compile(r"^[A-Za-z0-9_]+$")
_FORBIDDEN_SHELL_TOKENS = (
    "powershell",
    "pwsh",
    "cmd.exe",
    "cmd ",
    "bash",
    "sh ",
    "wscript",
    "cscript",
    "curl ",
    "wget ",
    "certutil",
    "python ",
)
_CHAINING_RE = re.compile(r"[;&|`\r\n]")
_NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?$")


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    requires_confirmation: bool = False


class CommandValidator:
    """Validates typed commands and raw allowlisted console script lines."""

    def __init__(
        self,
        max_quantity: int = 100000,
        allowlisted_commands: list[str] | None = None,
    ) -> None:
        self.max_quantity = max(1, int(max_quantity))
        raw_allow = allowlisted_commands if allowlisted_commands is not None else DEFAULT_ALLOWLISTED_COMMANDS
        self.allowlist = {c.strip().lower() for c in raw_allow if c.strip()}

    def validate_form_id(self, form_id: str, label: str = "FormID") -> list[str]:
        cleaned = form_id.strip()
        if cleaned.lower().startswith("0x"):
            cleaned = cleaned[2:]
        if not cleaned:
            return [f"{label} is empty or unresolved."]
        if not _HEX_FORMID_RE.match(cleaned):
            return [f"Invalid {label} '{form_id}': must be 1–8 hexadecimal digits."]
        if int(cleaned, 16) == 0:
            return [f"Invalid {label} '{form_id}': FormID cannot be 00000000."]
        return []

    def validate(self, cmd: BaseCommand) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        needs_confirm = bool(cmd.requires_confirmation)

        if isinstance(cmd, (AddItemCommand, RemoveItemCommand)):
            errors.extend(self.validate_form_id(cmd.form_id))
            if not isinstance(cmd.quantity, int) or isinstance(cmd.quantity, bool):
                errors.append("Quantity must be an integer.")
            elif cmd.quantity < 1:
                errors.append("Quantity must be at least 1.")
            elif cmd.quantity > self.max_quantity:
                errors.append(f"Quantity {cmd.quantity} exceeds configured maximum ({self.max_quantity}).")
            if isinstance(cmd, AddItemCommand) and cmd.expected_record_type in {"NPC_", "CELL", "WTHR", "PERK", "SPEL", "SHOU"}:
                errors.append(
                    f"Record type '{cmd.expected_record_type}' cannot be passed to player.additem."
                )

        elif isinstance(cmd, EquipItemCommand):
            errors.extend(self.validate_form_id(cmd.form_id))

        elif isinstance(cmd, (AddPerkCommand, RemovePerkCommand, AddSpellCommand, RemoveSpellCommand, TeachWordCommand, UnlockWordCommand)):
            errors.extend(self.validate_form_id(cmd.form_id))

        elif isinstance(cmd, (SetActorValueCommand, ModActorValueCommand, ForceActorValueCommand)):
            av = cmd.actor_value.strip().lower()
            if av not in VALID_ACTOR_VALUES:
                errors.append(f"Actor value '{cmd.actor_value}' is not in the supported list.")
            val = cmd.delta if isinstance(cmd, ModActorValueCommand) else cmd.value
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                errors.append("Value must be numeric.")
            elif abs(val) > 1_000_000:
                errors.append("Numeric value is out of safe bounds (-1,000,000 to 1,000,000).")

        elif isinstance(cmd, ModDragonSoulsCommand):
            if not isinstance(cmd.delta, int) or isinstance(cmd.delta, bool) or abs(cmd.delta) > 500:
                errors.append("Dragon soul adjustment must be an integer between -500 and 500.")

        elif isinstance(cmd, PlaceAtMeCommand):
            errors.extend(self.validate_form_id(cmd.form_id))
            if not isinstance(cmd.count, int) or isinstance(cmd.count, bool) or cmd.count < 1 or cmd.count > 25:
                errors.append("Spawn count must be between 1 and 25 to prevent game instability.")
            needs_confirm = True

        elif isinstance(cmd, PlayerMoveToCommand):
            errors.extend(self.validate_form_id(cmd.reference_id, label="ReferenceID"))
            warnings.append(
                "player.moveto requires a runtime ReferenceID (not a BaseID). Verify the ID is a placed reference."
            )
            needs_confirm = True

        elif isinstance(cmd, CenterOnCellCommand):
            edid = cmd.editor_id.strip()
            if not edid:
                errors.append("Cell EditorID is empty.")
            elif not _EDID_RE.match(edid):
                errors.append(
                    f"Invalid cell EditorID '{edid}': only alphanumeric characters and underscores are permitted."
                )

        elif isinstance(cmd, ForceWeatherCommand):
            errors.extend(self.validate_form_id(cmd.form_id, label="Weather FormID"))

        elif isinstance(cmd, SetGlobalCommand):
            name = cmd.name.strip()
            if not _EDID_RE.match(name):
                errors.append(f"Invalid global variable name '{name}'.")
            if isinstance(cmd.value, bool) or not isinstance(cmd.value, (int, float)) or cmd.value < 0 or cmd.value > 10000:
                errors.append("Global value must be between 0 and 10000.")

        elif isinstance(cmd, SetGameHourCommand):
            if isinstance(cmd.hour, bool) or not isinstance(cmd.hour, (int, float)) or not (0.0 <= cmd.hour < 24.0):
                errors.append("Game hour must be between 0 and 23.99.")

        elif isinstance(cmd, ToggleCommand):
            if cmd.toggle_name.strip().lower() not in VALID_TOGGLES:
                errors.append(f"Unsupported toggle command '{cmd.toggle_name}'.")

        elif isinstance(cmd, MapMarkersCommand):
            pass

        elif isinstance(cmd, SetLevelCommand):
            if not isinstance(cmd.level, int) or isinstance(cmd.level, bool) or cmd.level < 1 or cmd.level > 1000:
                errors.append("Character level must be an integer between 1 and 1000.")

        elif isinstance(cmd, RawConsoleCommand):
            return self.validate_raw_line(cmd.command_text)

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            requires_confirmation=needs_confirm,
        )

    def validate_raw_line(self, line: str) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        stripped = line.strip()

        if not stripped:
            return ValidationResult(valid=False, errors=["Command line is empty."])

        if _CHAINING_RE.search(line):
            return ValidationResult(
                valid=False,
                errors=["Command chaining, pipes, backticks, and multiline injection are not permitted."],
            )

        low = stripped.lower()
        for bad in _FORBIDDEN_SHELL_TOKENS:
            if bad in low:
                return ValidationResult(
                    valid=False,
                    errors=[f"Operating-system or shell command token '{bad.strip()}' is blocked."],
                )

        parts = stripped.split()
        verb = parts[0].lower()
        if verb not in self.allowlist:
            return ValidationResult(
                valid=False,
                errors=[f"Command '{verb}' is not in the configured command allowlist."],
            )

        args = parts[1:]
        needs_confirm = verb in ADVANCED_SCRIPT_COMMANDS

        # Argument-level verification for common allowlisted verbs
        if verb in {"player.additem", "player.removeitem"}:
            if len(args) != 2:
                errors.append(f"{verb} requires exactly 2 arguments: <FormID> <Quantity>.")
            else:
                errors.extend(self.validate_form_id(args[0]))
                if not args[1].isdigit() or int(args[1]) < 1 or int(args[1]) > self.max_quantity:
                    errors.append(f"Quantity '{args[1]}' must be an integer between 1 and {self.max_quantity}.")
        elif verb in {
            "player.equipitem",
            "player.addspell",
            "player.removespell",
            "player.addperk",
            "player.removeperk",
            "player.teachword",
            "unlockword",
            "fw",
            "sw",
        }:
            if len(args) < 1:
                errors.append(f"{verb} requires a FormID argument.")
            else:
                errors.extend(self.validate_form_id(args[0]))
        elif verb == "player.placeatme":
            if len(args) < 1 or len(args) > 2:
                errors.append("player.placeatme requires <FormID> [count].")
            else:
                errors.extend(self.validate_form_id(args[0]))
                if len(args) == 2 and (not args[1].isdigit() or not (1 <= int(args[1]) <= 25)):
                    errors.append("Spawn count must be between 1 and 25.")
        elif verb in {"player.moveto", "moveto"}:
            if len(args) != 1:
                errors.append(f"{verb} requires <ReferenceID>.")
            else:
                errors.extend(self.validate_form_id(args[0], label="ReferenceID"))
        elif verb in {"player.setav", "player.modav", "player.forceav"}:
            if len(args) != 2:
                errors.append(f"{verb} requires <ActorValue> <Number>.")
            else:
                if args[0].lower() not in VALID_ACTOR_VALUES:
                    warnings.append(f"Unrecognized ActorValue '{args[0]}' — verify spelling.")
                if not _NUM_RE.match(args[1]):
                    errors.append(f"Value '{args[1]}' must be numeric.")
        elif verb == "coc":
            if len(args) != 1 or not _EDID_RE.match(args[0]):
                errors.append("coc requires a single alphanumeric Cell EditorID.")
        elif verb == "set":
            if len(args) != 3 or args[1].lower() != "to" or not _EDID_RE.match(args[0]) or not _NUM_RE.match(args[2]):
                errors.append("set syntax must be: set <GlobalName> to <Number>.")
        elif verb == "setgamehour":
            if len(args) != 1 or not _NUM_RE.match(args[0]) or not (0.0 <= float(args[0]) < 24.0):
                errors.append("setgamehour requires a number between 0 and 23.99.")
        elif verb == "player.setlevel":
            if len(args) != 1 or not args[0].isdigit() or not (1 <= int(args[0]) <= 1000):
                errors.append("player.setlevel requires an integer between 1 and 1000.")
        elif verb == "tmm":
            if len(args) < 1 or args[0] not in {"0", "1"}:
                errors.append("tmm requires 0 or 1.")

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            requires_confirmation=needs_confirm,
        )
