"""Synthetic binary plugin builder used strictly for Mock/Dev Mode and automated tests.

Generates genuine TES4 `.esm`, `.esl`, and `.esp` binary files on disk so the
exact same discovery -> parser -> FormID resolver -> SQLite pipeline runs end-to-end
without embedding any hardcoded game data into production paths.
"""

from __future__ import annotations

import struct
from pathlib import Path

from discovery.models import SkyrimInstallation
from discovery.plugin_discovery import FLAG_LIGHT, FLAG_LOCALIZED, FLAG_MASTER
from parser.tes4_binary_parser import FLAG_COMPRESSED


def _subrec(sig: bytes, data: bytes) -> bytes:
    return sig + struct.pack("<H", len(data)) + data


def _zstr(text: str) -> bytes:
    return text.encode("utf-8") + b"\x00"


def _record(sig: bytes, form_id: int, payload: bytes, flags: int = 0, form_version: int = 44) -> bytes:
    import zlib

    body = payload
    rec_flags = flags
    if flags & FLAG_COMPRESSED:
        body = struct.pack("<I", len(payload)) + zlib.compress(payload)
    header = struct.pack("<4sIIIIHH", sig, len(body), rec_flags, form_id & 0xFFFFFFFF, 0, form_version, 0)
    return header + body


def _grup(label: bytes, records_bytes: bytes, group_type: int = 0) -> bytes:
    total = 24 + len(records_bytes)
    header = struct.pack("<4sI4sIII", b"GRUP", total, label, group_type, 0, 0)
    return header + records_bytes


def build_plugin_bytes(
    groups: list[tuple[bytes, bytes]],
    masters: list[str] | None = None,
    flags: int = 0,
    author: str = "Synthetic Fixture",
    description: str = "Test fixture plugin",
    form_version: int = 44,
) -> bytes:
    num_records = len(groups)
    tes4_payload = _subrec(b"HEDR", struct.pack("<fII", 1.7, num_records, 0x800))
    tes4_payload += _subrec(b"CNAM", _zstr(author))
    tes4_payload += _subrec(b"SNAM", _zstr(description))
    for m in masters or []:
        tes4_payload += _subrec(b"MAST", _zstr(m))
        tes4_payload += _subrec(b"DATA", struct.pack("<Q", 0))
    out = _record(b"TES4", 0, tes4_payload, flags=flags, form_version=form_version)
    for label, body in groups:
        out += _grup(label, body, group_type=0)
    return out


def build_strings_table(entries: dict[int, str], length_prefixed: bool = False) -> bytes:
    blob = bytearray()
    directory = bytearray()
    for str_id, text in entries.items():
        offset = len(blob)
        directory += struct.pack("<II", str_id, offset)
        encoded = text.encode("utf-8") + b"\x00"
        if length_prefixed:
            blob += struct.pack("<I", len(encoded))
        blob += encoded
    return struct.pack("<II", len(entries), len(blob)) + bytes(directory) + bytes(blob)


def create_mock_skyrim_fixture(root_dir: Path) -> SkyrimInstallation:
    """Create a small synthetic Skyrim-like directory with ESM, ESL, ESP, and localized strings.

    Strictly for development/testing without a real Skyrim installation.
    All records use clearly synthetic names/IDs rather than claiming to be real game data.
    """
    data_dir = root_dir / "Data"
    strings_dir = data_dir / "Strings"
    strings_dir.mkdir(parents=True, exist_ok=True)

    # Localized string tables for MockCore.esm
    loc_strings = {
        101: "Sample Iron Blade",
        102: "Sample Nordic Bow",
        103: "Sample Practice Arrow",
        104: "Sample Warden Helmet",
        105: "Sample Warden Cuirass",
        106: "Sample Warden Gauntlets",
        107: "Sample Warden Boots",
        108: "Sample Warden Shield",
        109: "Sample Vitality Potion",
        110: "Sample Frostbark Root",
        111: "Sample Restore Vitality",
        112: "Sample Ember Bolt Spell",
        113: "Sample Guildmaster Perk",
        114: "Sample Watch Captain",
        115: "Sample Citadel Hall",
        116: "Sample Clear Twilight",
        117: "Sample Gold Coin",
        118: "Sample Lockpick",
        119: "Sample Steel Ingot",
        120: "Sample Frost Breath Word",
        121: "Sample Storm Shout",
        122: "Sample Common Soul Gem",
    }
    (strings_dir / "MockCore_English.STRINGS").write_bytes(build_strings_table(loc_strings, length_prefixed=False))

    # Build MockCore.esm (localized ESM master at slot 00)
    def loc_full(sid: int) -> bytes:
        return _subrec(b"FULL", struct.pack("<I", sid))

    kywd_grp = _record(b"KYWD", 0x00001001, _subrec(b"EDID", _zstr("WeapTypeSword")))
    kywd_grp += _record(b"KYWD", 0x00001002, _subrec(b"EDID", _zstr("VendorItemOreIngot")))
    kywd_grp += _record(b"KYWD", 0x00001003, _subrec(b"EDID", _zstr("AmmoBolt")))

    mgef_grp = _record(
        b"MGEF",
        0x00002001,
        _subrec(b"EDID", _zstr("MockRestoreVitality")) + loc_full(111) + _subrec(b"DATA", struct.pack("<If", 0, 1.5)),
    )

    weap_grp = _record(
        b"WEAP",
        0x00003001,
        _subrec(b"EDID", _zstr("MockIronBlade"))
        + loc_full(101)
        + _subrec(b"KWDA", struct.pack("<I", 0x00001001))
        + _subrec(b"DATA", struct.pack("<IfH", 45, 9.0, 11))
        + _subrec(b"DNAM", struct.pack("<B3sff", 1, b"\x00\x00\x00", 1.0, 1.0))
        + _subrec(b"CRDT", struct.pack("<H", 5)),
    )
    weap_grp += _record(
        b"WEAP",
        0x00003002,
        _subrec(b"EDID", _zstr("MockNordicBow"))
        + loc_full(102)
        + _subrec(b"DATA", struct.pack("<IfH", 120, 7.0, 14))
        + _subrec(b"DNAM", struct.pack("<B3sff", 7, b"\x00\x00\x00", 0.85, 1.0)),
    )

    ammo_grp = _record(
        b"AMMO",
        0x00004001,
        _subrec(b"EDID", _zstr("MockPracticeArrow"))
        + loc_full(103)
        + _subrec(b"DATA", struct.pack("<IIfIf", 0, 0, 8.0, 2, 0.0)),
    )

    armo_grp = b""
    for idx, (edid, sid, slot, rating, wt, val) in enumerate(
        [
            ("MockWardenHelmet", 104, 0x0001, 18.0, 4.0, 150),
            ("MockWardenCuirass", 105, 0x0004, 38.0, 18.0, 420),
            ("MockWardenGauntlets", 106, 0x0008, 14.0, 3.0, 110),
            ("MockWardenBoots", 107, 0x0080, 14.0, 4.0, 110),
            ("MockWardenShield", 108, 0x0200, 26.0, 10.0, 200),
        ],
        start=1,
    ):
        armo_grp += _record(
            b"ARMO",
            0x00005000 + idx,
            _subrec(b"EDID", _zstr(edid))
            + loc_full(sid)
            + _subrec(b"BOD2", struct.pack("<II", slot, 1))
            + _subrec(b"DATA", struct.pack("<If", val, wt))
            + _subrec(b"DNAM", struct.pack("<I", int(rating * 100))),
        )

    alch_grp = _record(
        b"ALCH",
        0x00006001,
        _subrec(b"EDID", _zstr("MockVitalityPotion"))
        + loc_full(109)
        + _subrec(b"DATA", struct.pack("<f", 0.5))
        + _subrec(b"ENIT", struct.pack("<II", 75, 0))
        + _subrec(b"EFID", struct.pack("<I", 0x00002001))
        + _subrec(b"EFIT", struct.pack("<fII", 50.0, 0, 0)),
    )

    ingr_grp = _record(
        b"INGR",
        0x00006101,
        _subrec(b"EDID", _zstr("MockFrostbarkRoot"))
        + loc_full(110)
        + _subrec(b"DATA", struct.pack("<f", 0.2))
        + _subrec(b"ENIT", struct.pack("<II", 12, 0))
        + _subrec(b"EFID", struct.pack("<I", 0x00002001))
        + _subrec(b"EFIT", struct.pack("<fII", 10.0, 0, 5)),
    )

    slgm_grp = _record(
        b"SLGM",
        0x00006201,
        _subrec(b"EDID", _zstr("MockCommonSoulGem"))
        + loc_full(122)
        + _subrec(b"DATA", struct.pack("<If", 50, 0.25))
        + _subrec(b"SLCP", bytes([3])),
    )

    misc_grp = _record(
        b"MISC",
        0x00007001,
        _subrec(b"EDID", _zstr("Gold001")) + loc_full(117) + _subrec(b"DATA", struct.pack("<If", 1, 0.0)),
    )
    misc_grp += _record(
        b"MISC",
        0x00007002,
        _subrec(b"EDID", _zstr("Lockpick")) + loc_full(118) + _subrec(b"DATA", struct.pack("<If", 2, 0.0)),
    )
    misc_grp += _record(
        b"MISC",
        0x00007003,
        _subrec(b"EDID", _zstr("MockSteelIngot"))
        + loc_full(119)
        + _subrec(b"KWDA", struct.pack("<I", 0x00001002))
        + _subrec(b"DATA", struct.pack("<If", 20, 1.0)),
    )

    spel_grp = _record(
        b"SPEL",
        0x00008001,
        _subrec(b"EDID", _zstr("MockEmberBolt"))
        + loc_full(112)
        + _subrec(b"SPIT", struct.pack("<IIIIII", 28, 0, 0, 0, 0, 0))
        + _subrec(b"EFID", struct.pack("<I", 0x00002001))
        + _subrec(b"EFIT", struct.pack("<fII", 25.0, 0, 1)),
    )

    woop_grp = _record(
        b"WOOP",
        0x00008101,
        _subrec(b"EDID", _zstr("MockFrostWord")) + loc_full(120) + _subrec(b"TNAM", _zstr("Frost")),
    )

    shou_grp = _record(
        b"SHOU",
        0x00008201,
        _subrec(b"EDID", _zstr("MockStormShout"))
        + loc_full(121)
        + _subrec(b"SNAM", struct.pack("<IIf", 0x00008101, 0x00008001, 15.0)),
    )

    perk_grp = _record(
        b"PERK",
        0x00009001,
        _subrec(b"EDID", _zstr("MockGuildmasterPerk")) + loc_full(113) + _subrec(b"DATA", bytes([0, 0, 1])),
    )

    npc_grp = _record(
        b"NPC_",
        0x0000A001,
        _subrec(b"EDID", _zstr("MockWatchCaptain"))
        + loc_full(114)
        + _subrec(b"ACBS", struct.pack("<IHHH", 0, 100, 100, 22)),
    )

    cell_grp = _record(
        b"CELL",
        0x0000B001,
        _subrec(b"EDID", _zstr("MockCitadelHall")) + loc_full(115) + _subrec(b"DATA", struct.pack("<H", 1)),
    )

    wthr_grp = _record(
        b"WTHR",
        0x0000C001,
        _subrec(b"EDID", _zstr("MockClearTwilight")) + loc_full(116),
    )

    core_bytes = build_plugin_bytes(
        [
            (b"KYWD", kywd_grp),
            (b"MGEF", mgef_grp),
            (b"WEAP", weap_grp),
            (b"AMMO", ammo_grp),
            (b"ARMO", armo_grp),
            (b"ALCH", alch_grp),
            (b"INGR", ingr_grp),
            (b"SLGM", slgm_grp),
            (b"MISC", misc_grp),
            (b"SPEL", spel_grp),
            (b"WOOP", woop_grp),
            (b"SHOU", shou_grp),
            (b"PERK", perk_grp),
            (b"NPC_", npc_grp),
            (b"CELL", cell_grp),
            (b"WTHR", wthr_grp),
        ],
        flags=FLAG_MASTER | FLAG_LOCALIZED,
    )
    (data_dir / "MockCore.esm").write_bytes(core_bytes)

    # Build a Light Plugin (ESL-flagged) referencing MockCore.esm as master 0x00 -> resolves to FE0008xx
    esl_weap = _record(
        b"WEAP",
        0x01000801,
        _subrec(b"EDID", _zstr("MockLightDagger"))
        + _subrec(b"FULL", _zstr("Sample Light-Slot Dagger"))
        + _subrec(b"DATA", struct.pack("<IfH", 80, 2.5, 9))
        + _subrec(b"DNAM", struct.pack("<B3sff", 2, b"\x00\x00\x00", 1.3, 0.7)),
    )
    esl_ingr = _record(
        b"INGR",
        0x01000802,
        _subrec(b"EDID", _zstr("MockMoonMoss"))
        + _subrec(b"FULL", _zstr("Sample Moon Moss"))
        + _subrec(b"DATA", struct.pack("<f", 0.1))
        + _subrec(b"ENIT", struct.pack("<II", 18, 0))
        + _subrec(b"EFID", struct.pack("<I", 0x00002001))  # master 00 MGEF
        + _subrec(b"EFIT", struct.pack("<fII", 12.0, 0, 5)),
    )
    (data_dir / "MockExpansion.esl").write_bytes(
        build_plugin_bytes(
            [(b"WEAP", esl_weap), (b"INGR", esl_ingr)],
            masters=["MockCore.esm"],
            flags=FLAG_MASTER | FLAG_LIGHT,
        )
    )

    # Write loadorder.txt & plugins.txt
    loadorder_path = root_dir / "loadorder.txt"
    plugins_path = root_dir / "plugins.txt"
    loadorder_path.write_text("MockCore.esm\nMockExpansion.esl\n", encoding="utf-8")
    plugins_path.write_text("*MockCore.esm\n*MockExpansion.esl\n", encoding="utf-8")

    return SkyrimInstallation(
        detected=True,
        install_dir=root_dir,
        data_dir=data_dir,
        executable_path=None,
        executable_version="MOCK-DEV",
        plugins_txt_path=plugins_path,
        loadorder_txt_path=loadorder_path,
        detection_source="mock_mode",
        anniversary_content_detected=False,
        creation_club_plugins=[],
    )
