"""Pure-Python Bethesda TES4 binary plugin parser (ESM / ESP / ESL)."""

from __future__ import annotations

import logging
import struct
import zlib
from pathlib import Path
from typing import Any

from parser.models import PluginParseResult, RawRecord
from parser.strings_reader import LocalizedStringStore

logger = logging.getLogger(__name__)

# Record header flags
FLAG_DELETED = 0x00000020
FLAG_LOCALIZED = 0x00000080
FLAG_COMPRESSED = 0x00040000

# Record types indexed by Dragonborn Control Center
TARGET_SIGNATURES = {
    b"KYWD",
    b"MGEF",
    b"WEAP",
    b"AMMO",
    b"ARMO",
    b"ALCH",
    b"INGR",
    b"SLGM",
    b"MISC",
    b"KEYM",
    b"SCRL",
    b"BOOK",
    b"SPEL",
    b"SHOU",
    b"WOOP",
    b"PERK",
    b"NPC_",
    b"CELL",
    b"WTHR",
}

# Top-level GRUP labels worth descending into (WRLD contains child CELL groups)
DESCEND_GRUP_LABELS = TARGET_SIGNATURES | {b"WRLD"}


def _decode_zstring(data: bytes) -> str:
    raw = data.split(b"\x00", 1)[0]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _read_text_or_localized(
    data: bytes,
    is_localized: bool,
    strings: LocalizedStringStore | None,
    kind: str = "strings",
) -> tuple[str, int | None]:
    if is_localized and len(data) == 4:
        str_id = struct.unpack("<I", data)[0]
        if strings is not None:
            resolved = strings.get_string(str_id, kind=kind)
            return resolved, str_id
        return "", str_id
    return _decode_zstring(data), None


def _iter_subrecords(payload: bytes):
    """Yield (signature_bytes, data_bytes) from a record payload, supporting XXXX."""
    pos = 0
    end = len(payload)
    extended_size: int | None = None
    while pos + 6 <= end:
        sub_sig = payload[pos : pos + 4]
        sub_len = struct.unpack_from("<H", payload, pos + 4)[0]
        pos += 6
        if extended_size is not None:
            sub_len = extended_size
            extended_size = None
        if pos + sub_len > end:
            break
        sub_data = payload[pos : pos + sub_len]
        pos += sub_len
        if sub_sig == b"XXXX" and len(sub_data) == 4:
            extended_size = struct.unpack("<I", sub_data)[0]
            continue
        yield sub_sig, sub_data


def _parse_record_payload(
    sig: str,
    raw_form_id: int,
    flags: int,
    form_version: int,
    source_plugin: str,
    payload: bytes,
    is_localized: bool,
    strings: LocalizedStringStore | None,
) -> RawRecord:
    rec = RawRecord(
        signature=sig,
        raw_form_id=raw_form_id,
        flags=flags,
        form_version=form_version,
        source_plugin=source_plugin,
        is_deleted=bool(flags & FLAG_DELETED),
    )

    current_effect_id: int | None = None

    for sub_sig, sub_data in _iter_subrecords(payload):
        if sub_sig == b"EDID":
            rec.editor_id = _decode_zstring(sub_data)
        elif sub_sig == b"FULL":
            text, str_id = _read_text_or_localized(sub_data, is_localized, strings, kind="strings")
            rec.full_name = text
            rec.full_name_id = str_id
        elif sub_sig == b"DESC":
            text, str_id = _read_text_or_localized(sub_data, is_localized, strings, kind="dlstrings")
            rec.description = text
            rec.description_id = str_id
        elif sub_sig == b"KWDA":
            count = len(sub_data) // 4
            for i in range(count):
                rec.keyword_raw_ids.append(struct.unpack_from("<I", sub_data, i * 4)[0])
        elif sub_sig == b"EFID" and len(sub_data) == 4:
            current_effect_id = struct.unpack("<I", sub_data)[0]
        elif sub_sig == b"EFIT" and len(sub_data) >= 12 and current_effect_id is not None:
            magnitude, area, duration = struct.unpack_from("<fII", sub_data, 0)
            rec.effects.append(
                {
                    "raw_effect_id": current_effect_id,
                    "magnitude": round(float(magnitude), 2),
                    "area": int(area),
                    "duration": int(duration),
                }
            )
            current_effect_id = None
        elif sub_sig == b"DATA":
            _parse_data_subrecord(sig, sub_data, rec.fields)
        elif sub_sig == b"DNAM":
            _parse_dnam_subrecord(sig, sub_data, rec.fields)
        elif sub_sig == b"BOD2" and len(sub_data) >= 8:
            # Skyrim SE/AE biped body template: uint32 body_slots, uint32 armor_type (0=Light, 1=Heavy, 2=Clothing)
            body_slots, armor_type = struct.unpack_from("<II", sub_data, 0)
            rec.fields["body_slots"] = int(body_slots)
            rec.fields["armor_type"] = int(armor_type)
        elif sub_sig == b"BODT" and len(sub_data) >= 12:
            # Older LE-style body template fallback
            body_slots, _flags, armor_type = struct.unpack_from("<III", sub_data, 0)
            rec.fields["body_slots"] = int(body_slots)
            rec.fields["armor_type"] = int(armor_type)
        elif sub_sig == b"ENIT":
            _parse_enit_subrecord(sig, sub_data, rec.fields)
        elif sub_sig == b"SPIT" and len(sub_data) >= 24:
            spell_cost, spell_flags, spell_type = struct.unpack_from("<III", sub_data, 0)
            rec.fields["spell_cost"] = int(spell_cost)
            rec.fields["spell_flags"] = int(spell_flags)
            rec.fields["spell_type"] = int(spell_type)
        elif sub_sig == b"ACBS" and sig == "NPC_" and len(sub_data) >= 10:
            npc_flags, _mag, _stam, level = struct.unpack_from("<IHHH", sub_data, 0)
            rec.fields["npc_flags"] = int(npc_flags)
            rec.fields["actor_level"] = int(level)
        elif sub_sig == b"CRDT" and sig == "WEAP" and len(sub_data) >= 8:
            crit_dmg = struct.unpack_from("<H", sub_data, 0)[0]
            rec.fields["crit_damage"] = int(crit_dmg)
        elif sub_sig == b"SLCP" and sig == "SLGM" and len(sub_data) >= 1:
            rec.fields["soul_capacity"] = int(sub_data[0])
        elif sub_sig == b"SOUL" and sig == "SLGM" and len(sub_data) >= 1:
            rec.fields["contained_soul"] = int(sub_data[0])
        elif sub_sig == b"TNAM" and sig == "WOOP":
            text, _ = _read_text_or_localized(sub_data, is_localized, strings, kind="strings")
            rec.fields["translation"] = text
        elif sub_sig == b"SNAM" and sig == "SHOU" and len(sub_data) >= 12:
            word_id, spell_id, recovery = struct.unpack_from("<IIf", sub_data, 0)
            words = rec.fields.setdefault("words", [])
            words.append(
                {
                    "word_raw_id": word_id,
                    "spell_raw_id": spell_id,
                    "recovery_time": round(float(recovery), 2),
                }
            )
        elif sub_sig == b"CNAM" and sig == "WOOP":
            rec.fields["dragon_text"] = _decode_zstring(sub_data)
        elif sub_sig == b"OBND":
            pass
        elif sub_sig == b"WCTR":
            pass
        elif sub_sig == b"RNAM" and sig == "ARMO":
            pass
        elif sub_sig == b"MGEF":
            pass
        elif sub_sig == b"VTCK":
            pass

    return rec


def _parse_data_subrecord(sig: str, data: bytes, fields: dict[str, Any]) -> None:
    if sig == "WEAP" and len(data) >= 10:
        value, weight, damage = struct.unpack_from("<IfH", data, 0)
        fields["value"] = int(value)
        fields["weight"] = round(float(weight), 2)
        fields["damage"] = int(damage)
    elif sig == "AMMO" and len(data) >= 16:
        # Skyrim SE AMMO DATA: uint32 projectile, uint32 flags, float damage, uint32 value
        # (Some variants append float weight if len >= 20)
        _proj, ammo_flags, damage, value = struct.unpack_from("<IIfI", data, 0)
        fields["ammo_flags"] = int(ammo_flags)
        fields["damage"] = round(float(damage), 2)
        fields["value"] = int(value)
        if len(data) >= 20:
            fields["weight"] = round(float(struct.unpack_from("<f", data, 16)[0]), 2)
    elif sig == "ARMO" and len(data) >= 8:
        value, weight = struct.unpack_from("<If", data, 0)
        fields["value"] = int(value)
        fields["weight"] = round(float(weight), 2)
    elif sig in {"ALCH", "INGR"} and len(data) >= 4:
        weight = struct.unpack_from("<f", data, 0)[0]
        fields["weight"] = round(float(weight), 2)
    elif sig in {"MISC", "SLGM", "KEYM", "SCRL"} and len(data) >= 8:
        value, weight = struct.unpack_from("<If", data, 0)
        fields["value"] = int(value)
        fields["weight"] = round(float(weight), 2)
    elif sig == "BOOK" and len(data) >= 16:
        # BOOK DATA: uint8 flags, uint8 type, uint16 unused, uint32 teaches, uint32 value, float weight
        book_flags, book_type, _unused, teaches, value, weight = struct.unpack_from("<BBHIIf", data, 0)
        fields["book_flags"] = int(book_flags)
        fields["book_type"] = int(book_type)
        fields["teaches"] = int(teaches)
        fields["value"] = int(value)
        fields["weight"] = round(float(weight), 2)
    elif sig == "CELL" and len(data) >= 2:
        fields["cell_flags"] = int(struct.unpack_from("<H", data, 0)[0])
    elif sig == "PERK" and len(data) >= 3:
        fields["perk_playable"] = bool(data[2])
    elif sig == "MGEF" and len(data) >= 8:
        mgef_flags, base_cost = struct.unpack_from("<If", data, 0)
        fields["mgef_flags"] = int(mgef_flags)
        fields["base_cost"] = round(float(base_cost), 2)


def _parse_dnam_subrecord(sig: str, data: bytes, fields: dict[str, Any]) -> None:
    if sig == "WEAP" and len(data) >= 12:
        # Skyrim SE WEAP DNAM: uint8 anim_type, 3 pad, float speed, float reach, ...
        anim_type = int(data[0])
        speed, reach = struct.unpack_from("<ff", data, 4)
        fields["anim_type"] = anim_type
        fields["speed"] = round(float(speed), 2)
        fields["reach"] = round(float(reach), 2)
    elif sig == "ARMO" and len(data) >= 4:
        # Stored as rating * 100
        raw_rating = struct.unpack_from("<I", data, 0)[0]
        fields["armor_rating"] = round(raw_rating / 100.0, 2)


def _parse_enit_subrecord(sig: str, data: bytes, fields: dict[str, Any]) -> None:
    if sig in {"ALCH", "INGR"} and len(data) >= 8:
        value, enit_flags = struct.unpack_from("<II", data, 0)
        fields["value"] = int(value)
        fields["enit_flags"] = int(enit_flags)


def parse_plugin_pure_python(
    path: Path,
    strings: LocalizedStringStore | None = None,
) -> PluginParseResult:
    """Parse a Skyrim SE/AE plugin file (`.esm`, `.esp`, `.esl`) in pure Python."""
    result = PluginParseResult(plugin_name=path.name, backend="pure_python")
    try:
        blob = path.read_bytes()
    except OSError as exc:
        result.error = f"Could not read plugin '{path.name}': {exc}"
        return result

    total_len = len(blob)
    if total_len < 24:
        result.error = f"Plugin '{path.name}' is smaller than a 24-byte TES4 header."
        return result

    sig0, size0, flags0, _fid0, _vc1, _fver, _vc2 = struct.unpack_from("<4sIIIIHH", blob, 0)
    if sig0 != b"TES4":
        result.error = f"Plugin '{path.name}' does not begin with TES4 header (got {sig0!r})."
        return result

    is_localized = bool(flags0 & FLAG_LOCALIZED)
    if is_localized:
        if strings is not None and not strings.is_empty:
            result.strings_source = strings.source
        else:
            result.strings_source = "missing"
            result.warnings.append(
                f"Plugin '{path.name}' is localized, but matching string tables were not found."
            )
    else:
        result.strings_source = "inline"

    pos = 24 + size0

    def walk(start: int, end: int, depth: int = 0) -> None:
        cursor = start
        while cursor + 24 <= end:
            rec_sig = blob[cursor : cursor + 4]
            if rec_sig == b"GRUP":
                group_size, label, group_type = struct.unpack_from("<I4sI", blob, cursor + 4)
                if group_size < 24 or cursor + group_size > end:
                    result.warnings.append(
                        f"Malformed GRUP at offset {cursor} in '{path.name}' (size={group_size})."
                    )
                    break
                # Top-level group (type 0): skip irrelevant record groups completely for speed.
                if group_type == 0:
                    if label in DESCEND_GRUP_LABELS:
                        walk(cursor + 24, cursor + group_size, depth + 1)
                else:
                    # Child group (interior/exterior cell blocks inside CELL/WRLD).
                    if depth < 8:
                        walk(cursor + 24, cursor + group_size, depth + 1)
                cursor += group_size
                continue

            data_size, rec_flags, raw_form_id, _rvc1, form_version, _rvc2 = struct.unpack_from(
                "<IIIIHH", blob, cursor + 4
            )
            payload_start = cursor + 24
            payload_end = payload_start + data_size
            cursor = payload_end
            if payload_end > end:
                result.warnings.append(
                    f"Truncated record {rec_sig!r} ({raw_form_id:08X}) in '{path.name}'."
                )
                break

            if rec_sig not in TARGET_SIGNATURES:
                continue

            if rec_flags & FLAG_DELETED:
                result.deleted_count += 1
                continue

            raw_payload = blob[payload_start:payload_end]
            if rec_flags & FLAG_COMPRESSED:
                if len(raw_payload) < 4:
                    result.warnings.append(
                        f"Corrupt compressed record {rec_sig!r} ({raw_form_id:08X}) in '{path.name}'."
                    )
                    continue
                try:
                    raw_payload = zlib.decompress(raw_payload[4:])
                except zlib.error as exc:
                    result.warnings.append(
                        f"Failed to decompress {rec_sig!r} ({raw_form_id:08X}) in '{path.name}': {exc}"
                    )
                    continue

            try:
                parsed = _parse_record_payload(
                    sig=rec_sig.decode("ascii", errors="replace"),
                    raw_form_id=raw_form_id,
                    flags=rec_flags,
                    form_version=form_version,
                    source_plugin=path.name,
                    payload=raw_payload,
                    is_localized=is_localized,
                    strings=strings,
                )
                result.records.append(parsed)
            except Exception as exc:
                result.warnings.append(
                    f"Failed to parse {rec_sig!r} ({raw_form_id:08X}) in '{path.name}': {exc}"
                )

    walk(pos, total_len)
    return result
