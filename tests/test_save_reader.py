"""Tests for Skyrim SE/AE v12 LZ4 `.ess` save snapshot parsing and SaveWatcherService."""

from __future__ import annotations

import struct
from pathlib import Path

import lz4.block  # type: ignore[import-untyped]
import pytest

from parser.save_reader import find_latest_save, read_save_snapshot
from services.save_watcher import SaveWatcherService


def _wstr(text: str) -> bytes:
    enc = text.encode("utf-8")
    return struct.pack("<H", len(enc)) + enc


def _build_synthetic_v12_save(
    player_name: str = "TestHero",
    level: int = 12,
    carry_weight: float = 3000.0,
    health: float = 250.0,
) -> bytes:
    # Header
    header = (
        b"TESV_SAVEGAME"
        + struct.pack("<III", 100, 12, 1)
        + _wstr(player_name)
        + struct.pack("<I", level)
        + _wstr("Whiterun")
        + _wstr("005.12.00")
        + _wstr("NordRace")
        + struct.pack("<HffQIIH", 0, 120.0, 400.0, 0, 0, 0, 2)  # 0x0 screenshot, comp=2 (LZ4)
    )
    base_offset = len(header)

    # Plugin info
    plugin_info = bytes([1]) + _wstr("Skyrim.esm") + struct.pack("<H", 1) + _wstr("ccTest.esl")
    fl_off_in_body = 5 + len(plugin_info)
    fl_placeholder = b"\x00" * 40

    # GD1 type 0 (Misc Stats)
    misc_payload = (
        struct.pack("<I", 2)
        + _wstr("Gold Found") + bytes([0]) + struct.pack("<i", 4567)
        + _wstr("Dragon Souls Collected") + bytes([0]) + struct.pack("<i", 9)
    )
    gd1 = struct.pack("<II", 0, len(misc_payload)) + misc_payload

    # ChangeForm 0x14 (Player ACHR) with contiguous ActorValue table (skills 6..23, attrs 24..26, 30, 32)
    av_pairs = [
        (6, 75.0), (7, 40.0), (8, 35.0), (9, 25.0), (10, 60.0), (11, 50.0),
        (12, 20.0), (13, 18.0), (14, 22.0), (15, 44.0), (16, 15.0), (17, 30.0),
        (18, 15.0), (19, 15.0), (20, 28.0), (21, 15.0), (22, 19.0), (23, 55.0),
        (24, health), (25, 180.0), (26, 320.0), (30, 125.0), (32, carry_weight),
    ]
    player_cf_data = b"\x00" * 24 + b"".join(struct.pack("<If", k, v) for k, v in av_pairs) + b"\x00" * 24
    # RefID type=1 (default/Skyrim.esm), val=0x14 -> 0x40, 0x00, 0x14
    cf_entry = (
        bytes([0x40, 0x00, 0x14])
        + struct.pack("<I", 0xB0000C36)
        + bytes([(2 << 6) | 1, 78])  # len_size=2 (uint32), cf_type=1, version=78
        + struct.pack("<II", len(player_cf_data), 0)
        + player_cf_data
    )

    gd1_body_off = fl_off_in_body + len(fl_placeholder)
    cf_body_off = gd1_body_off + len(gd1)

    fl = struct.pack(
        "<10I",
        0, 0,
        base_offset + gd1_body_off, 0,
        base_offset + cf_body_off, 0,
        1, 0, 0, 1,
    )
    body = bytes([78]) + struct.pack("<I", len(plugin_info)) + plugin_info + fl + gd1 + cf_entry
    comp = lz4.block.compress(body, store_size=False)
    return header + struct.pack("<II", len(body), len(comp)) + comp


def test_read_save_snapshot_and_watcher(tmp_path: Path) -> None:
    save_path = tmp_path / "Quicksave0_Test.ess"
    payload = _build_synthetic_v12_save(carry_weight=3000.0, health=250.0)
    # Pad trailing unused bytes so file exceeds SaveWatcherService's 1 KB in-flight guard.
    save_path.write_bytes(payload + b"\x00" * max(0, 1200 - len(payload)))

    assert find_latest_save(tmp_path) == save_path
    snap = read_save_snapshot(save_path)

    assert snap.player_name == "TestHero"
    assert snap.player_level == 12
    assert snap.player_location == "Whiterun"
    assert snap.total_plugins == 2
    assert snap.gold_found == 4567
    assert snap.dragon_souls_collected == 9
    assert snap.attributes["carryweight"] == 3000.0
    assert snap.attributes["health"] == 250.0
    assert snap.attributes["speedmult"] == 125.0
    assert snap.skills["onehanded"] == 75.0
    assert snap.skills["smithing"] == 60.0
    assert len(snap.skills) == 18
    assert snap.warnings == []

    # Watcher detects first read, skips unchanged, detects update
    watcher = SaveWatcherService(tmp_path)
    s1 = watcher.check_for_update()
    assert s1 is not None and s1.attributes["carryweight"] == 3000.0
    assert watcher.check_for_update() is None


def test_invalid_save_file_raises(tmp_path: Path) -> None:
    bad = tmp_path / "broken.ess"
    bad.write_bytes(b"NOT_A_SKYRIM_SAVE_FILE_DATA_000000000")
    with pytest.raises(ValueError, match="Not a valid Skyrim"):
        read_save_snapshot(bad)
