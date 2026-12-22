"""Read-only parser for Skyrim SE/AE (v12) .ess save files.

Extracts verified character metadata, active plugin lists, misc stats, core
attributes (Health, Magicka, Stamina, Carry Weight, Speed %), and all 18 skills
strictly from disk — zero SKSE, zero DLLs, zero memory reading.
"""

from __future__ import annotations

import logging
import math
import struct
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

# Documented Skyrim SE/AE ActorValue indices
AV_INDEX_TO_NAME: dict[int, str] = {
    6: "onehanded",
    7: "twohanded",
    8: "marksman",
    9: "block",
    10: "smithing",
    11: "heavyarmor",
    12: "lightarmor",
    13: "pickpocket",
    14: "lockpicking",
    15: "sneak",
    16: "alchemy",
    17: "speechcraft",
    18: "alteration",
    19: "conjuration",
    20: "destruction",
    21: "illusion",
    22: "restoration",
    23: "enchanting",
    24: "health",
    25: "magicka",
    26: "stamina",
    27: "healrate",
    28: "magickarate",
    29: "staminarate",
    30: "speedmult",
    31: "inventoryweight",
    32: "carryweight",
    144: "dragonsouls",
}

ATTRIBUTE_KEYS = frozenset({"health", "magicka", "stamina", "carryweight", "speedmult"})
SKILL_KEYS = frozenset(AV_INDEX_TO_NAME[i] for i in range(6, 24))


@dataclass
class SaveSnapshot:
    """Verified character state snapshot read from a Skyrim SE/AE `.ess` file."""

    save_path: Path
    save_name: str
    modified_time: str
    save_version: int
    player_name: str
    player_level: int
    player_location: str
    game_date: str
    player_race: str
    current_xp: float
    next_level_xp: float
    full_plugins: list[str] = field(default_factory=list)
    light_plugins: list[str] = field(default_factory=list)
    misc_stats: dict[str, int] = field(default_factory=dict)
    attributes: dict[str, float] = field(default_factory=dict)
    skills: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def total_plugins(self) -> int:
        return len(self.full_plugins) + len(self.light_plugins)

    @property
    def dragon_souls_collected(self) -> int | None:
        return self.misc_stats.get("Dragon Souls Collected")

    @property
    def gold_found(self) -> int | None:
        return self.misc_stats.get("Gold Found")


def _read_wstring(buf: bytes, offset: int) -> tuple[str, int]:
    if offset + 2 > len(buf):
        raise ValueError("Truncated wstring length")
    n = struct.unpack_from("<H", buf, offset)[0]
    offset += 2
    if offset + n > len(buf):
        raise ValueError("Truncated wstring body")
    return buf[offset : offset + n].decode("utf-8", errors="replace"), offset + n


def _decompress_payload(raw: bytes, uncomp_len: int, comp_type: int) -> bytes:
    if comp_type == 0:
        return raw
    if comp_type == 1:
        return zlib.decompress(raw)
    if comp_type == 2:
        import lz4.block  # type: ignore[import-untyped]

        return lz4.block.decompress(raw, uncompressed_size=uncomp_len)
    raise ValueError(f"Unsupported .ess compression type: {comp_type}")


def _extract_misc_stats(body: bytes, gd1_body_off: int, gd1_count: int) -> dict[str, int]:
    stats: dict[str, int] = {}
    cur = gd1_body_off
    for _ in range(gd1_count):
        if cur + 8 > len(body):
            break
        gtype, glen = struct.unpack_from("<II", body, cur)
        cur += 8
        chunk_end = cur + glen
        if chunk_end > len(body):
            break
        if gtype == 0 and glen >= 4:
            sc = cur
            count = struct.unpack_from("<I", body, sc)[0]
            sc += 4
            for _ in range(count):
                if sc + 7 > chunk_end:
                    break
                name, sc = _read_wstring(body, sc)
                if sc + 5 > chunk_end:
                    break
                sc += 1  # category byte
                val = struct.unpack_from("<i", body, sc)[0]
                sc += 4
                stats[name] = int(val)
            break
        cur = chunk_end
    return stats


def _is_plausible_av_value(av_id: int, val: float) -> bool:
    if not math.isfinite(val):
        return False
    if 6 <= av_id <= 23:
        return 0.0 <= val <= 5000.0
    if av_id in (24, 25, 26, 32):
        return 0.0 <= val <= 10_000_000.0
    if av_id == 30:
        return 0.0 <= val <= 5000.0
    return abs(val) <= 10_000_000.0


def _extract_player_actor_values(cf_raw: bytes) -> dict[int, float]:
    """Locate the contiguous strictly-increasing (uint32 av_id, float32 value) table in ACHR 0x14.

    Avoids hardcoded offsets or guessed stat values so it works across modlists and builds.
    """
    n = len(cf_raw)
    if n < 64:
        return {}

    # Anchor search on candidate AV 24 (Health) or AV 6 (OneHanded) followed by increasing IDs.
    best: dict[int, float] = {}
    anchor_bytes = struct.pack("<I", 24)
    search_pos = 0

    while True:
        idx = cf_raw.find(anchor_bytes, search_pos)
        if idx == -1 or idx + 8 > n:
            break
        search_pos = idx + 1

        # Quick check: Health value must be plausible and followed by AV 25/26/30/32 or similar > 24.
        if idx + 16 > n:
            continue
        health_val = struct.unpack_from("<f", cf_raw, idx + 4)[0]
        next_id = struct.unpack_from("<I", cf_raw, idx + 8)[0]
        if not (1.0 <= health_val <= 1_000_000.0 and 25 <= next_id <= 60):
            continue

        # Walk backward in 8-byte steps while strictly decreasing valid AV IDs (0..200)
        start = idx
        while start >= 8:
            prev_id, prev_val = struct.unpack_from("<If", cf_raw, start - 8)
            cur_id = struct.unpack_from("<I", cf_raw, start)[0]
            if 0 <= prev_id < cur_id <= 200 and _is_plausible_av_value(prev_id, prev_val):
                start -= 8
            else:
                break

        # Walk forward collecting the full strictly-increasing table
        table: dict[int, float] = {}
        cur = start
        last_id = -1
        while cur + 8 <= n:
            av_id, val = struct.unpack_from("<If", cf_raw, cur)
            if last_id < av_id <= 200 and _is_plausible_av_value(av_id, val):
                table[av_id] = round(float(val), 2)
                last_id = av_id
                cur += 8
            else:
                break

        # Validate that this candidate genuinely holds core attributes & skills
        core_hits = sum(1 for k in (6, 7, 8, 9, 10, 11, 12, 24, 25, 26) if k in table)
        if core_hits >= 6 and len(table) > len(best):
            best = table
            if len(best) >= 20:
                break

    return best


def _find_player_changeform(body: bytes, cf_body_off: int, cf_count: int) -> bytes | None:
    cur = cf_body_off
    end = len(body)
    for _ in range(cf_count):
        if cur + 9 > end:
            break
        b0, b1, b2 = body[cur], body[cur + 1], body[cur + 2]
        cur += 3
        ref_type = (b0 >> 6) & 0x3
        ref_val = ((b0 & 0x3F) << 16) | (b1 << 8) | b2
        cur += 4  # change_flags
        meta = body[cur]
        cur += 1
        len_size = (meta >> 6) & 0x3
        cur += 1  # version
        if len_size == 0:
            if cur + 2 > end:
                break
            l1, l2 = body[cur], body[cur + 1]
            cur += 2
        elif len_size == 1:
            if cur + 4 > end:
                break
            l1, l2 = struct.unpack_from("<HH", body, cur)
            cur += 4
        else:
            if cur + 8 > end:
                break
            l1, l2 = struct.unpack_from("<II", body, cur)
            cur += 8
        if cur + l1 > end:
            break
        raw = body[cur : cur + l1]
        cur += l1
        if ref_type == 1 and ref_val == 0x14:
            if l2 > 0:
                return zlib.decompress(raw)
            return raw
    return None


def find_latest_save(saves_dir: Path | None) -> Path | None:
    """Return the most recently modified `.ess` save file in `saves_dir`."""
    if saves_dir is None or not saves_dir.is_dir():
        return None
    candidates = [p for p in saves_dir.iterdir() if p.is_file() and p.suffix.lower() == ".ess"]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime_ns)


def read_save_snapshot(save_path: Path) -> SaveSnapshot:
    """Read header, plugins, misc stats, and player ActorValues from a Skyrim SE/AE `.ess` save."""
    stat = save_path.stat()
    data = save_path.read_bytes()
    if len(data) < 32 or data[:13] != b"TESV_SAVEGAME":
        raise ValueError(f"Not a valid Skyrim .ess save file: {save_path.name}")

    pos = 13
    _header_size, save_version, _save_num = struct.unpack_from("<III", data, pos)
    pos += 12

    player_name, pos = _read_wstring(data, pos)
    player_level = struct.unpack_from("<I", data, pos)[0]
    pos += 4
    player_loc, pos = _read_wstring(data, pos)
    game_date, pos = _read_wstring(data, pos)
    player_race, pos = _read_wstring(data, pos)
    _player_sex = struct.unpack_from("<H", data, pos)[0]
    pos += 2
    cur_xp, max_xp = struct.unpack_from("<ff", data, pos)
    pos += 8
    pos += 8  # FILETIME
    shot_w, shot_h = struct.unpack_from("<II", data, pos)
    pos += 8

    comp_type = 0
    if save_version >= 12:
        comp_type = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        shot_bytes = shot_w * shot_h * 4
    else:
        shot_bytes = shot_w * shot_h * 3

    pos += shot_bytes
    base_offset = pos

    if save_version >= 12:
        uncomp_len, comp_len = struct.unpack_from("<II", data, pos)
        pos += 8
        body = _decompress_payload(data[pos : pos + comp_len], uncomp_len, comp_type)
    else:
        body = data[pos:]

    snap = SaveSnapshot(
        save_path=save_path,
        save_name=save_path.name,
        modified_time=datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        save_version=int(save_version),
        player_name=player_name,
        player_level=int(player_level),
        player_location=player_loc,
        game_date=game_date,
        player_race=player_race,
        current_xp=round(float(cur_xp), 1),
        next_level_xp=round(float(max_xp), 1),
    )

    try:
        plugin_info_size = struct.unpack_from("<I", body, 1)[0]
        pcur = 5
        full_cnt = body[pcur]
        pcur += 1
        for _ in range(full_cnt):
            pname, pcur = _read_wstring(body, pcur)
            snap.full_plugins.append(pname)
        if save_version >= 12 and pcur + 2 <= 5 + plugin_info_size:
            light_cnt = struct.unpack_from("<H", body, pcur)[0]
            pcur += 2
            for _ in range(light_cnt):
                pname, pcur = _read_wstring(body, pcur)
                snap.light_plugins.append(pname)

        fl_off = 5 + plugin_info_size
        _fid_off, _unk3_off, gd1_off, _gd2_off, cf_off, _gd3_off, gd1_cnt, _gd2_cnt, _gd3_cnt, cf_cnt = (
            struct.unpack_from("<10I", body, fl_off)
        )

        # SE/AE v12 stores absolute uncompressed stream offsets relative to `base_offset`.
        gd1_body_off = gd1_off - base_offset if save_version >= 12 else gd1_off - base_offset
        cf_body_off = cf_off - base_offset if save_version >= 12 else cf_off - base_offset

        if 0 <= gd1_body_off < len(body):
            snap.misc_stats = _extract_misc_stats(body, gd1_body_off, gd1_cnt)

        if 0 <= cf_body_off < len(body):
            player_cf = _find_player_changeform(body, cf_body_off, cf_cnt)
            if player_cf is not None:
                avs = _extract_player_actor_values(player_cf)
                for av_id, val in avs.items():
                    key = AV_INDEX_TO_NAME.get(av_id)
                    if not key:
                        continue
                    if key in ATTRIBUTE_KEYS:
                        snap.attributes[key] = val
                    elif key in SKILL_KEYS:
                        snap.skills[key] = val
                if not avs:
                    snap.warnings.append("Player ChangeForm found, but ActorValue table layout was not recognized.")
            else:
                snap.warnings.append("Player ChangeForm (0x14) was not found in this save.")
    except Exception as exc:
        logger.warning("Partial save parse for %s: %s", save_path.name, exc)
        snap.warnings.append(f"Header parsed; detailed stats unavailable ({exc}).")

    return snap
