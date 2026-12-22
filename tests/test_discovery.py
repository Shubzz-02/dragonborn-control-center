"""Tests for Steam VDF parsing, plugin discovery, and load-order resolution."""

from __future__ import annotations

from pathlib import Path

from discovery.load_order import resolve_load_order
from discovery.plugin_discovery import FLAG_LIGHT, FLAG_MASTER, discover_plugins
from discovery.steam_discovery import parse_vdf_simple
from services.mock_data_service import build_plugin_bytes


def test_parse_vdf_libraryfolders() -> None:
    sample = '''
    "libraryfolders"
    {
        "0"
        {
            "path" "C:\\\\Program Files (x86)\\\\Steam"
            "label" ""
        }
        "1"
        {
            "path" "D:\\\\SteamLibrary"
        }
    }
    '''
    parsed = parse_vdf_simple(sample)
    lf = parsed["libraryfolders"]
    assert isinstance(lf, dict)
    assert lf["0"]["path"] == r"C:\Program Files (x86)\Steam"
    assert lf["1"]["path"] == r"D:\SteamLibrary"


def test_plugin_discovery_and_corrupt_isolation(tmp_path: Path) -> None:
    data = tmp_path / "Data"
    data.mkdir()
    (data / "Alpha.esm").write_bytes(build_plugin_bytes([], flags=FLAG_MASTER))
    (data / "Beta.esl").write_bytes(build_plugin_bytes([], flags=FLAG_MASTER | FLAG_LIGHT))
    (data / "Broken.esp").write_bytes(b"NOT_A_TES4_HEADER_BYTES!!")

    headers, errors = discover_plugins(data)
    names = [h.filename for h in headers]
    assert "Alpha.esm" in names
    assert "Beta.esl" in names
    assert "Broken.esp" not in names
    assert len(errors) == 1
    assert "Broken.esp" in errors[0]


def test_load_order_changes_slot_prefixes(tmp_path: Path) -> None:
    data = tmp_path / "Data"
    data.mkdir()
    (data / "Skyrim.esm").write_bytes(build_plugin_bytes([], flags=FLAG_MASTER))
    (data / "ModA.esp").write_bytes(build_plugin_bytes([], masters=["Skyrim.esm"]))
    (data / "ModB.esp").write_bytes(build_plugin_bytes([], masters=["Skyrim.esm"]))
    (data / "Light1.esl").write_bytes(build_plugin_bytes([], masters=["Skyrim.esm"], flags=FLAG_MASTER | FLAG_LIGHT))
    (data / "Light2.esp").write_bytes(build_plugin_bytes([], masters=["Skyrim.esm"], flags=FLAG_LIGHT))

    headers, _ = discover_plugins(data)

    plugins_txt = tmp_path / "plugins.txt"
    plugins_txt.write_text("*ModA.esp\n*ModB.esp\n*Light1.esl\n*Light2.esp\n", encoding="utf-8")
    lo1 = resolve_load_order(headers, plugins_txt_path=plugins_txt)
    map1 = {e.header.filename: e.prefix_display for e in lo1}
    assert map1["Skyrim.esm"] == "00"
    assert map1["ModA.esp"] == "01"
    assert map1["ModB.esp"] == "02"
    assert map1["Light1.esl"] == "FE000"
    assert map1["Light2.esp"] == "FE001"

    # Reverse ModA/ModB order
    plugins_txt.write_text("*ModB.esp\n*ModA.esp\n*Light2.esp\n*Light1.esl\n", encoding="utf-8")
    lo2 = resolve_load_order(headers, plugins_txt_path=plugins_txt)
    map2 = {e.header.filename: e.prefix_display for e in lo2}
    assert map2["ModB.esp"] == "01"
    assert map2["ModA.esp"] == "02"
    assert map2["Light1.esl"] == "FE000"  # true .esl master group precedes .esp-fe!
    assert map2["Light2.esp"] == "FE001"
