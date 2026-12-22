"""Reader for Skyrim .STRINGS, .ILSTRINGS, and .DLSTRINGS localization tables."""

from __future__ import annotations

import logging
import struct
from pathlib import Path

logger = logging.getLogger(__name__)


def parse_strings_bytes(data: bytes, length_prefixed: bool = False) -> dict[int, str]:
    """Parse a binary Bethesda string table into {string_id: text}.

    - `.STRINGS`: null-terminated strings (`length_prefixed=False`).
    - `.ILSTRINGS` and `.DLSTRINGS`: UInt32 byte length (including trailing NUL)
      followed by string bytes (`length_prefixed=True`).
    Skyrim SE/AE uses UTF-8; fall back to cp1252 if invalid UTF-8 bytes are found.
    """
    if len(data) < 8:
        return {}

    count, data_size = struct.unpack_from("<II", data, 0)
    dir_end = 8 + count * 8
    if dir_end > len(data):
        logger.warning("Truncated string table directory: need %d bytes, have %d", dir_end, len(data))
        return {}

    blob = data[dir_end : dir_end + data_size] if (dir_end + data_size <= len(data)) else data[dir_end:]
    blob_len = len(blob)

    table: dict[int, str] = {}
    for i in range(count):
        str_id, offset = struct.unpack_from("<II", data, 8 + i * 8)
        if offset >= blob_len:
            continue
        if length_prefixed:
            if offset + 4 > blob_len:
                continue
            str_len = struct.unpack_from("<I", blob, offset)[0]
            raw_slice = blob[offset + 4 : offset + 4 + str_len]
            raw_text = raw_slice.rstrip(b"\x00")
        else:
            nul_pos = blob.find(b"\x00", offset)
            raw_text = blob[offset:nul_pos] if nul_pos != -1 else blob[offset:]

        try:
            text = raw_text.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_text.decode("cp1252", errors="replace")
        table[str_id] = text

    return table


class LocalizedStringStore:
    """In-memory lookup across STRINGS, ILSTRINGS, and DLSTRINGS for one plugin."""

    def __init__(
        self,
        strings: dict[int, str] | None = None,
        ilstrings: dict[int, str] | None = None,
        dlstrings: dict[int, str] | None = None,
        source: str = "",
    ) -> None:
        self.strings = strings or {}
        self.ilstrings = ilstrings or {}
        self.dlstrings = dlstrings or {}
        self.source = source

    @property
    def is_empty(self) -> bool:
        return not (self.strings or self.ilstrings or self.dlstrings)

    def get_string(self, string_id: int | None, kind: str = "strings") -> str:
        if not string_id:
            return ""
        if kind == "dlstrings":
            return self.dlstrings.get(string_id) or self.strings.get(string_id, "")
        if kind == "ilstrings":
            return self.ilstrings.get(string_id) or self.strings.get(string_id, "")
        return (
            self.strings.get(string_id)
            or self.dlstrings.get(string_id)
            or self.ilstrings.get(string_id, "")
        )


def load_loose_strings(data_dir: Path, plugin_stem: str, language: str = "English") -> LocalizedStringStore:
    """Attempt to load loose localized string tables from Data/Strings."""
    strings_dir = data_dir / "Strings"
    if not strings_dir.is_dir():
        for child in data_dir.iterdir():
            if child.is_dir() and child.name.lower() == "strings":
                strings_dir = child
                break
        else:
            return LocalizedStringStore()

    files_lower = {f.name.lower(): f for f in strings_dir.iterdir() if f.is_file()}
    stem_low = plugin_stem.lower()
    lang_low = language.lower()

    def read_one(ext: str, length_prefixed: bool) -> dict[int, str]:
        target = f"{stem_low}_{lang_low}.{ext}"
        path = files_lower.get(target)
        if path is None:
            # Fallback to any English table if requested language is missing.
            path = files_lower.get(f"{stem_low}_english.{ext}")
        if path is None:
            return {}
        try:
            return parse_strings_bytes(path.read_bytes(), length_prefixed=length_prefixed)
        except OSError as exc:
            logger.warning("Failed to read string table %s: %s", path, exc)
            return {}

    strings = read_one("strings", False)
    ilstrings = read_one("ilstrings", True)
    dlstrings = read_one("dlstrings", True)

    source = "loose" if (strings or ilstrings or dlstrings) else ""
    return LocalizedStringStore(strings, ilstrings, dlstrings, source=source)
