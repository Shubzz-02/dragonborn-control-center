"""Typed command models and execution status lifecycle."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ExecutionStatus(str, Enum):
    PREPARED = "Prepared"
    VALIDATED = "Validated"
    SENT = "Sent"
    UNCONFIRMED = "Unconfirmed"
    FAILED = "Failed"


# Fixed Skyrim engine console ActorValue keywords (not game records/FormIDs).
CHARACTER_ATTRIBUTES: tuple[tuple[str, str, float, float], ...] = (
    ("health", "Health", 1.0, 100000.0),
    ("magicka", "Magicka", 1.0, 100000.0),
    ("stamina", "Stamina", 1.0, 100000.0),
    ("carryweight", "Carry Weight", 1.0, 100000.0),
    ("speedmult", "Movement Speed (%)", 10.0, 500.0),
)

SKILLS: tuple[tuple[str, str], ...] = (
    ("onehanded", "One-Handed"),
    ("twohanded", "Two-Handed"),
    ("marksman", "Archery"),
    ("block", "Block"),
    ("smithing", "Smithing"),
    ("heavyarmor", "Heavy Armour"),
    ("lightarmor", "Light Armour"),
    ("sneak", "Sneak"),
    ("alchemy", "Alchemy"),
    ("enchanting", "Enchanting"),
    ("lockpicking", "Lockpicking"),
    ("pickpocket", "Pickpocket"),
    ("speechcraft", "Speech"),
    ("destruction", "Destruction"),
    ("restoration", "Restoration"),
    ("conjuration", "Conjuration"),
    ("alteration", "Alteration"),
    ("illusion", "Illusion"),
)

VALID_ACTOR_VALUES: frozenset[str] = frozenset(
    [k for k, _, _, _ in CHARACTER_ATTRIBUTES]
    + [k for k, _ in SKILLS]
    + ["dragonsouls", "healrate", "magickarate", "staminarate"]
)

VALID_TOGGLES: frozenset[str] = frozenset({"tgm", "tcl", "tfc", "tm", "tai", "tcai"})

# Commands that require explicit confirmation in the custom script editor.
ADVANCED_SCRIPT_COMMANDS: frozenset[str] = frozenset(
    {"player.placeatme", "moveto", "player.moveto", "coc", "tmm", "tai", "tcai", "showracemenu", "player.setlevel"}
)


@dataclass(frozen=True)
class BaseCommand:
    category: str = "general"
    label: str = ""
    item_name: str = ""
    form_id: str = ""
    quantity: int | None = None
    requires_confirmation: bool = False


@dataclass(frozen=True)
class AddItemCommand(BaseCommand):
    form_id: str = ""
    quantity: int = 1
    category: str = "inventory"
    expected_record_type: str = ""


@dataclass(frozen=True)
class EquipItemCommand(BaseCommand):
    form_id: str = ""
    category: str = "equipment"


@dataclass(frozen=True)
class RemoveItemCommand(BaseCommand):
    form_id: str = ""
    quantity: int = 1
    category: str = "inventory"


@dataclass(frozen=True)
class SetActorValueCommand(BaseCommand):
    actor_value: str = ""
    value: float = 0.0
    category: str = "character"


@dataclass(frozen=True)
class ModActorValueCommand(BaseCommand):
    actor_value: str = ""
    delta: float = 0.0
    category: str = "character"


@dataclass(frozen=True)
class ForceActorValueCommand(BaseCommand):
    actor_value: str = ""
    value: float = 0.0
    category: str = "character"


@dataclass(frozen=True)
class AddPerkCommand(BaseCommand):
    form_id: str = ""
    category: str = "perks"


@dataclass(frozen=True)
class RemovePerkCommand(BaseCommand):
    form_id: str = ""
    category: str = "perks"


@dataclass(frozen=True)
class AddSpellCommand(BaseCommand):
    form_id: str = ""
    category: str = "spells"


@dataclass(frozen=True)
class RemoveSpellCommand(BaseCommand):
    form_id: str = ""
    category: str = "spells"


@dataclass(frozen=True)
class TeachWordCommand(BaseCommand):
    form_id: str = ""
    category: str = "shouts"


@dataclass(frozen=True)
class UnlockWordCommand(BaseCommand):
    form_id: str = ""
    category: str = "shouts"


@dataclass(frozen=True)
class ModDragonSoulsCommand(BaseCommand):
    delta: int = 1
    category: str = "shouts"


@dataclass(frozen=True)
class PlaceAtMeCommand(BaseCommand):
    form_id: str = ""
    count: int = 1
    category: str = "npcs"
    requires_confirmation: bool = True


@dataclass(frozen=True)
class PlayerMoveToCommand(BaseCommand):
    reference_id: str = ""
    category: str = "npcs"
    requires_confirmation: bool = True


@dataclass(frozen=True)
class CenterOnCellCommand(BaseCommand):
    editor_id: str = ""
    category: str = "world"


@dataclass(frozen=True)
class ForceWeatherCommand(BaseCommand):
    form_id: str = ""
    category: str = "world"


@dataclass(frozen=True)
class SetGlobalCommand(BaseCommand):
    name: str = ""
    value: float = 0.0
    category: str = "world"


@dataclass(frozen=True)
class SetGameHourCommand(BaseCommand):
    hour: float = 12.0
    category: str = "world"


@dataclass(frozen=True)
class ToggleCommand(BaseCommand):
    toggle_name: str = ""
    category: str = "world"


@dataclass(frozen=True)
class MapMarkersCommand(BaseCommand):
    show_all: bool = True
    category: str = "world"


@dataclass(frozen=True)
class SetLevelCommand(BaseCommand):
    level: int = 1
    category: str = "character"


@dataclass(frozen=True)
class RawConsoleCommand(BaseCommand):
    command_text: str = ""
    category: str = "script"


@dataclass
class QueuedCommand:
    """Wrapper representing a command travelling through build -> validate -> dispatch."""

    command: BaseCommand
    command_text: str = ""
    status: ExecutionStatus = ExecutionStatus.PREPARED
    error_message: str = ""
    target_window: str = ""
    dry_run: bool = False
    warnings: list[str] = field(default_factory=list)
