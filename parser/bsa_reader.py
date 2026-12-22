"""Minimal, reliable Bethesda BSA archive reader (v105 LZ4 for SE/AE & v103/v104 zlib)."""

from __future__ import annotations

import logging
import struct
import zlib
from pathlib import Path

from parser.strings_reader import LocalizedStringStore, parse_strings_bytes

logger = logging.getLogger(__name__)

# Archive header flags
ARCHIVE_FLAG_DIR_NAMES = 0x0001
ARCHIVE_FLAG_FILE_NAMES = 0x0002
ARCHIVE_FLAG_COMPRESSED = 0x0004
ARCHIVE_FLAG_EMBED_FILE_NAMES = 0x0100

# File record size mask / toggle compression bit
FILE_SIZE_MASK = 0x3FFFFFFF
FILE_COMPRESSED_TOGGLE = 0x40000000


def _read_bzstring(data: bytes, offset: int) -> tuple[str, int]:
    """Read length-prefixed NUL-terminated string used in BSA folder/embedded names."""
    length = data[offset]
    raw = data[offset + 1 : offset + 1 + length]
    return raw.rstrip(b"\x00").decode("utf-8", errors="replace"), offset + 1 + length


def _read_zstring(data: bytes, offset: int) -> tuple[str, int]:
    nul = data.find(b"\x00", offset)
    if nul == -1:
        return data[offset:].decode("utf-8", errors="replace"), len(data)
    return data[offset:nul].decode("utf-8", errors="replace"), nul + 1


def _decompress_lz4(payload: bytes, uncompressed_size: int) -> bytes:
    """Decompress a Skyrim SE/AE BSA v105 LZ4 frame/block payload."""
    try:
        import lz4.frame  # type: ignore[import-untyped]
        import lz4.block  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError("The 'lz4' package is required to extract BSA v105 files.") from exc

    # Standard Skyrim SE/AE v105 uses LZ4 frame format (magic 04 22 4D 18).
    if payload[:4] == b"\x04\x22\x4d\x18":
        return lz4.frame.decompress(payload)
    # Fallback to raw LZ4 block decompression if non-frame payload encountered.
    return lz4.block.decompress(payload, uncompressed_size=uncompressed_size)


class BSAReader:
    """Read-only index and selective extractor for BSA v103/v104/v105 archives."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.version = 0
        self.archive_flags = 0
        # Maps lowercased virtual path "strings/skyrim_english.strings" -> (offset, raw_size, is_compressed)
        self.entries: dict[str, tuple[int, int, bool]] = {}
        self._load_index()

    def _load_index(self) -> None:
        with self.path.open("rb") as fh:
            hdr = fh.read(36)
            if len(hdr) < 36:
                raise ValueError(f"BSA too small: {self.path.name}")
            magic, version, offset, arch_flags, folder_count, file_count, total_folder_len, total_file_len, _file_flags = struct.unpack(
                "<4sIIIIIIII", hdr
            )
            if magic != b"BSA\x00":
                raise ValueError(f"Not a valid BSA archive: {self.path.name}")
            self.version = version
            self.archive_flags = arch_flags
            default_compressed = bool(arch_flags & ARCHIVE_FLAG_COMPRESSED)
            has_dir_names = bool(arch_flags & ARCHIVE_FLAG_DIR_NAMES)
            has_file_names = bool(arch_flags & ARCHIVE_FLAG_FILE_NAMES)

            if not (has_dir_names and has_file_names):
                return

            fh.seek(offset)
            folder_rec_size = 24 if version >= 105 else 16
            folder_records: list[tuple[int, int]] = []
            for _ in range(folder_count):
                rec = fh.read(folder_rec_size)
                if len(rec) < folder_rec_size:
                    raise ValueError(f"Truncated BSA folder record in {self.path.name}")
                if version >= 105:
                    _fhash, f_count, _pad1, _f_offset = struct.unpack("<QIIQ", rec)
                else:
                    _fhash, f_count, _f_offset = struct.unpack("<QII", rec)
                folder_records.append((f_count, _f_offset))

            # Read folder blocks + file record tables
            file_entries_meta: list[tuple[str, int, int, bool]] = []
            for f_count, _ in folder_records:
                name_len_byte = fh.read(1)
                if not name_len_byte:
                    break
                name_len = name_len_byte[0]
                folder_name = fh.read(name_len).rstrip(b"\x00").decode("utf-8", errors="replace").replace("\\", "/")
                recs_bytes = fh.read(f_count * 16)
                for j in range(f_count):
                    _hash, size_raw, data_offset = struct.unpack_from("<QII", recs_bytes, j * 16)
                    actual_size = size_raw & FILE_SIZE_MASK
                    toggle = bool(size_raw & FILE_COMPRESSED_TOGGLE)
                    is_comp = (not default_compressed) if toggle else default_compressed
                    file_entries_meta.append((folder_name, actual_size, data_offset, is_comp))

            # Read file name block
            names_blob = fh.read(total_file_len)
            pos = 0
            for folder_name, actual_size, data_offset, is_comp in file_entries_meta:
                if pos >= len(names_blob):
                    break
                fname, pos = _read_zstring(names_blob, pos)
                vpath = f"{folder_name}/{fname}".lower().lstrip("/")
                self.entries[vpath] = (data_offset, actual_size, is_comp)

    def read_file(self, virtual_path: str) -> bytes | None:
        key = virtual_path.replace("\\", "/").lower().lstrip("/")
        meta = self.entries.get(key)
        if meta is None:
            return None
        data_offset, raw_size, is_comp = meta
        with self.path.open("rb") as fh:
            fh.seek(data_offset)
            chunk = fh.read(raw_size)

        pos = 0
        if self.archive_flags & ARCHIVE_FLAG_EMBED_FILE_NAMES and pos < len(chunk):
            name_len = chunk[pos]
            pos += 1 + name_len

        payload = chunk[pos:]
        if not is_comp:
            return payload

        if len(payload) < 4:
            return b""
        uncompressed_size = struct.unpack_from("<I", payload, 0)[0]
        comp_body = payload[4:]
        if self.version >= 105:
            return _decompress_lz4(comp_body, uncompressed_size)
        return zlib.decompress(comp_body)

    def extract_plugin_strings(self, plugin_stem: str, language: str = "English") -> LocalizedStringStore:
        """Extract matching .STRINGS/.ILSTRINGS/.DLSTRINGS for a plugin from this BSA."""
        stem_low = plugin_stem.lower()
        lang_low = language.lower()

        def try_ext(ext: str, length_prefixed: bool) -> dict[int, str]:
            for lang in (lang_low, "english"):
                target = f"strings/{stem_low}_{lang}.{ext}"
                if target in self.entries:
                    raw = self.read_file(target)
                    if raw:
                        return parse_strings_bytes(raw, length_prefixed=length_prefixed)
            return {}

        strings = try_ext("strings", False)
        ilstrings = try_ext("ilstrings", True)
        dlstrings = try_ext("dlstrings", True)
        source = f"bsa:{self.path.name}" if (strings or ilstrings or dlstrings) else ""
        return LocalizedStringStore(strings, ilstrings, dlstrings, source=source)


class BSAArchiveCache:
    """Caches opened BSA readers containing `strings/` entries during an indexing run."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self._readers: dict[str, BSAReader] = {}
        self._scanned = False

    def _scan_archives(self) -> None:
        if self._scanned:
            return
        self._scanned = True
        if not self.data_dir.is_dir():
            return
        for bsa_path in sorted(self.data_dir.glob("*.bsa"), key=lambda p: p.name.lower()):
            # Prioritize interface/plugin BSAs; skip huge texture/sound BSAs quickly by name.
            low = bsa_path.name.lower()
            if any(skip in low for skip in ("textures", "meshes", "sounds", "voices", "animations")):
                continue
            try:
                reader = BSAReader(bsa_path)
                if any(k.startswith("strings/") for k in reader.entries):
                    self._readers[low] = reader
            except Exception as exc:
                logger.debug("Skipping BSA %s: %s", bsa_path.name, exc)

    def find_strings_for_plugin(self, plugin_stem: str, language: str = "English") -> LocalizedStringStore:
        self._scan_archives()
        stem_low = plugin_stem.lower()
        # Check plugin's own BSA first, then Skyrim - Interface.bsa, then any remaining indexed BSA.
        preferred_order = [
            k for k in self._readers if k.startswith(stem_low)
        ] + [
            k for k in self._readers if "interface" in k and not k.startswith(stem_low)
        ] + [
            k for k in self._readers if "interface" not in k and not k.startswith(stem_low)
        ]

        for key in preferred_order:
            store = self._readers[key].extract_plugin_strings(plugin_stem, language=language)
            if not store.is_empty:
                return store
        return LocalizedStringStore()
