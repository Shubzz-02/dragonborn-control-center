"""Fast plugin discovery and TES4 header inspection (ESM/ESP/ESL)."""

from __future__ import annotations

import logging
import struct
from pathlib import Path

from discovery.models import PluginHeaderInfo

logger = logging.getLogger(__name__)

PLUGIN_EXTENSIONS = {".esm", ".esp", ".esl"}

# TES4 Record Header Flag bits (documented Bethesda format)
FLAG_MASTER = 0x00000001       # ESM flag
FLAG_LOCALIZED = 0x00000080    # Strings stored in external .STRINGS/.ILSTRINGS/.DLSTRINGS
FLAG_LIGHT = 0x00000200        # ESL light-plugin flag (FE slot)


def _decode_zstring(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")


def read_plugin_header(path: Path) -> PluginHeaderInfo:
    """Read only the initial TES4 record header from a Bethesda plugin file."""
    stat = path.stat()
    with path.open("rb") as fh:
        header = fh.read(24)
        if len(header) < 24:
            raise ValueError(f"Plugin file too small to contain TES4 header: {path.name}")

        sig, data_size, flags, _form_id, _vc1, form_version, _vc2 = struct.unpack(
            "<4sIIIIHH", header
        )
        if sig != b"TES4":
            raise ValueError(f"Expected TES4 header in {path.name}, got {sig!r}")

        payload = fh.read(data_size)
        if len(payload) < data_size:
            raise ValueError(f"Truncated TES4 header payload in {path.name}")

    author = ""
    description = ""
    masters: list[str] = []
    record_count = 0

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
        elif sub_sig == b"HEDR" and len(sub_data) >= 8:
            _version, num_records = struct.unpack_from("<fI", sub_data, 0)
            record_count = int(num_records)
        elif sub_sig == b"CNAM":
            author = _decode_zstring(sub_data)
        elif sub_sig == b"SNAM":
            description = _decode_zstring(sub_data)
        elif sub_sig == b"MAST":
            name = _decode_zstring(sub_data).strip()
            if name:
                masters.append(name)

    ext = path.suffix.lower()
    return PluginHeaderInfo(
        filename=path.name,
        path=path,
        file_size=stat.st_size,
        mtime_ns=stat.st_mtime_ns,
        flags=flags,
        form_version=form_version,
        author=author,
        description=description,
        masters=tuple(masters),
        record_count=record_count,
        is_master_flagged=bool(flags & FLAG_MASTER),
        is_light_flagged=bool(flags & FLAG_LIGHT),
        is_localized=bool(flags & FLAG_LOCALIZED),
        extension=ext,
        is_creation_club_prefix=path.name.lower().startswith("cc"),
    )


def discover_plugins(data_dir: Path) -> tuple[list[PluginHeaderInfo], list[str]]:
    """Scan a Skyrim Data directory for ESM/ESP/ESL plugins and parse their TES4 headers.

    Returns (headers, errors). Per-plugin failures are isolated and reported.
    """
    headers: list[PluginHeaderInfo] = []
    errors: list[str] = []

    if not data_dir.is_dir():
        errors.append(f"Data directory does not exist: {data_dir}")
        return headers, errors

    plugin_paths = sorted(
        (p for p in data_dir.iterdir() if p.is_file() and p.suffix.lower() in PLUGIN_EXTENSIONS),
        key=lambda p: p.name.lower(),
    )

    for path in plugin_paths:
        try:
            headers.append(read_plugin_header(path))
        except Exception as exc:
            msg = f"Failed to read plugin header for '{path.name}': {exc}"
            logger.warning(msg)
            errors.append(msg)

    return headers, errors
