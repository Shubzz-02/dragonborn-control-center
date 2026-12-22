"""Tests for pure-Python TES4 binary parsing, compressed records, and localized string tables."""

from __future__ import annotations

import struct
from pathlib import Path

from discovery.plugin_discovery import FLAG_LOCALIZED, FLAG_MASTER
from parser.plugin_parser import PluginParser
from parser.strings_reader import parse_strings_bytes
from parser.tes4_binary_parser import FLAG_COMPRESSED
from services.mock_data_service import (
    _record,
    _subrec,
    _zstr,
    build_plugin_bytes,
    build_strings_table,
)


def test_strings_table_formats() -> None:
    raw_s = build_strings_table({1: "Alpha", 2: "Nordic Blade"}, length_prefixed=False)
    assert parse_strings_bytes(raw_s, length_prefixed=False) == {1: "Alpha", 2: "Nordic Blade"}

    raw_dl = build_strings_table({10: "Long description text."}, length_prefixed=True)
    assert parse_strings_bytes(raw_dl, length_prefixed=True) == {10: "Long description text."}


def test_parse_compressed_and_localized_records(tmp_path: Path) -> None:
    data = tmp_path / "Data"
    sdir = data / "Strings"
    sdir.mkdir(parents=True)

    (sdir / "Sample_English.STRINGS").write_bytes(build_strings_table({42: "Localized Axe"}))
    (sdir / "Sample_English.DLSTRINGS").write_bytes(
        build_strings_table({99: "A sharp test axe."}, length_prefixed=True)
    )

    weap_payload = (
        _subrec(b"EDID", _zstr("TestLocAxe"))
        + _subrec(b"FULL", struct.pack("<I", 42))
        + _subrec(b"DESC", struct.pack("<I", 99))
        + _subrec(b"DATA", struct.pack("<IfH", 120, 11.0, 16))
        + _subrec(b"DNAM", struct.pack("<B3sff", 3, b"\x00\x00\x00", 0.9, 1.0))
    )
    plugin_bytes = build_plugin_bytes(
        [(b"WEAP", _record(b"WEAP", 0x00001001, weap_payload, flags=FLAG_COMPRESSED))],
        flags=FLAG_MASTER | FLAG_LOCALIZED,
    )
    plugin_path = data / "Sample.esm"
    plugin_path.write_bytes(plugin_bytes)

    parser = PluginParser(data_dir=data, language="English")
    res = parser.parse(plugin_path, is_localized=True)

    assert res.error is None
    assert res.strings_source == "loose"
    assert len(res.records) == 1
    rec = res.records[0]
    assert rec.full_name == "Localized Axe"
    assert rec.description == "A sharp test axe."
    assert rec.fields["damage"] == 16
    assert rec.fields["anim_type"] == 3


def test_bsa_v105_lz4_strings_extraction(tmp_path: Path) -> None:
    import lz4.frame  # type: ignore[import-untyped]
    from parser.bsa_reader import ARCHIVE_FLAG_COMPRESSED, ARCHIVE_FLAG_DIR_NAMES, ARCHIVE_FLAG_FILE_NAMES, BSAReader

    strings_raw = build_strings_table({7: "BSA Localized Sword"})
    compressed_payload = struct.pack("<I", len(strings_raw)) + lz4.frame.compress(strings_raw)

    folder_name = b"strings\x00"
    file_name = b"testmod_english.strings\x00"
    total_folder_len = len(folder_name)  # includes null terminator per BSA spec
    total_file_len = len(file_name)

    # Offsets: 36-byte header + 24-byte folder rec + (1 + len(folder_name) + 16-byte file rec) + len(file_name)
    folder_block_offset = 36 + 24
    file_data_offset = folder_block_offset + 1 + len(folder_name) + 16 + len(file_name)

    hdr = struct.pack(
        "<4sIIIIIIII",
        b"BSA\x00",
        105,
        36,
        ARCHIVE_FLAG_DIR_NAMES | ARCHIVE_FLAG_FILE_NAMES | ARCHIVE_FLAG_COMPRESSED,
        1,
        1,
        total_folder_len,
        total_file_len,
        0,
    )
    folder_rec = struct.pack("<QIIQ", 12345, 1, 0, file_data_offset)
    folder_block = bytes([len(folder_name)]) + folder_name
    file_rec = struct.pack("<QII", 67890, len(compressed_payload), file_data_offset)

    bsa_path = tmp_path / "TestMod.bsa"
    bsa_path.write_bytes(hdr + folder_rec + folder_block + file_rec + file_name + compressed_payload)

    reader = BSAReader(bsa_path)
    store = reader.extract_plugin_strings("TestMod", language="English")
    assert store.source == "bsa:TestMod.bsa"
    assert store.get_string(7) == "BSA Localized Sword"

