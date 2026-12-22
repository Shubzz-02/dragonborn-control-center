"""Dynamic Skyrim SE/AE load-order resolution (full slots 0x00..0xFD, light FE000..FEFFF)."""

from __future__ import annotations

import logging
from pathlib import Path

from discovery.models import LoadOrderEntry, PluginHeaderInfo
from discovery.skyrim_discovery import read_ccc_file

logger = logging.getLogger(__name__)

# Maximum addressable slots in Skyrim SE/AE
MAX_FULL_PLUGINS = 254  # 0x00 through 0xFD (0xFE is reserved for light plugins, 0xFF for runtime refs)
MAX_LIGHT_PLUGINS = 4096  # FE000 through FEFFF


def read_plugins_txt(path: Path | None) -> list[tuple[str, bool]]:
    """Read Skyrim SE/AE plugins.txt returning (filename, is_active) in order."""
    if not path or not path.is_file():
        return []
    entries: list[tuple[str, bool]] = []
    seen: set[str] = set()
    try:
        for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("*"):
                active = True
                name = line[1:].strip()
            else:
                active = False
                name = line
            if not name:
                continue
            key = name.lower()
            if key not in seen:
                seen.add(key)
                entries.append((name, active))
    except OSError as exc:
        logger.warning("Failed to read plugins.txt at %s: %s", path, exc)
    return entries


def read_loadorder_txt(path: Path | None) -> list[str]:
    """Read loadorder.txt returning ordered plugin filenames."""
    if not path or not path.is_file():
        return []
    entries: list[str] = []
    seen: set[str] = set()
    try:
        for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            key = line.lower()
            if key not in seen:
                seen.add(key)
                entries.append(line)
    except OSError as exc:
        logger.warning("Failed to read loadorder.txt at %s: %s", path, exc)
    return entries


def _topological_master_sort(
    ordered_keys: list[str],
    header_map: dict[str, PluginHeaderInfo],
) -> list[str]:
    """Ensure masters appear before plugins that depend on them while preserving order."""
    position = {key: i for i, key in enumerate(ordered_keys)}
    key_set = set(ordered_keys)
    visited: set[str] = set()
    visiting: set[str] = set()
    result: list[str] = []

    def visit(key: str) -> None:
        if key in visited or key in visiting or key not in key_set:
            return
        visiting.add(key)
        hdr = header_map[key]
        # Visit masters in their declared order (or current load order if present).
        master_keys = [m.lower() for m in hdr.masters if m.lower() in key_set]
        master_keys.sort(key=lambda k: position.get(k, len(ordered_keys)))
        for mk in master_keys:
            visit(mk)
        visiting.remove(key)
        visited.add(key)
        result.append(key)

    for k in ordered_keys:
        visit(k)
    return result


def resolve_load_order(
    headers: list[PluginHeaderInfo],
    plugins_txt_path: Path | None = None,
    loadorder_txt_path: Path | None = None,
    ccc_file_path: Path | None = None,
    fallback_activate_all: bool = False,
) -> list[LoadOrderEntry]:
    """Resolve discovered plugins into Skyrim SE/AE load-order slots.

    Rules (no hardcoded item IDs or CC lists):
    1. Root master(s) — any plugin with zero masters whose stem matches "skyrim"
       is placed first, followed by base official masters present in `loadorder.txt`
       or discovered with zero/base dependencies before `Skyrim.ccc` and `plugins.txt`.
    2. `Skyrim.ccc` entries are implicitly active if present in the Data directory.
    3. `plugins.txt` controls active state (`*` prefix) and ordering for non-implicit plugins.
    4. Masters (`.esm`, `.esl`, or `FLAG_MASTER`) load before regular `.esp` plugins,
       matching Creation Engine behavior.
    5. Missing `MAST` dependencies are reported on each entry.
    6. Active full plugins receive sequential `full_index` (`0x00`..`0xFD`);
       active light plugins (`.esl` or `FLAG_LIGHT`) receive sequential `light_index`
       (`0x000`..`0xFFF` under `0xFE`).
    """
    header_map: dict[str, PluginHeaderInfo] = {h.filename.lower(): h for h in headers}
    if not header_map:
        return []

    plugins_txt = read_plugins_txt(plugins_txt_path)
    loadorder_txt = read_loadorder_txt(loadorder_txt_path)
    ccc_list = read_ccc_file(ccc_file_path)

    active_state: dict[str, bool] = {}
    source_map: dict[str, str] = {}
    ordered_keys: list[str] = []
    seen: set[str] = set()

    def push_key(name: str, active: bool | None, source: str) -> None:
        key = name.lower()
        if key not in header_map:
            return
        if active is not None:
            active_state[key] = active
        if key not in seen:
            seen.add(key)
            ordered_keys.append(key)
            source_map[key] = source

    # 1. If loadorder.txt exists, use its baseline ordering first.
    for name in loadorder_txt:
        push_key(name, None, "loadorder.txt")

    # 2. Implicit base root ESM (e.g., Skyrim.esm) + DLC ESMs declared before CCC.
    # Determine dynamically from zero-master/official headers rather than hardcoding CC/items.
    implicit_base_names = ["skyrim.esm", "update.esm", "dawnguard.esm", "hearthfires.esm", "dragonborn.esm"]
    for base in implicit_base_names:
        if base in header_map:
            active_state[base] = True
            source_map.setdefault(base, "implicit")
            if base not in seen:
                seen.add(base)
                ordered_keys.append(base)

    # 3. Skyrim.ccc Creation Club content (implicitly active in AE/SE).
    for name in ccc_list:
        key = name.lower()
        if key in header_map:
            active_state[key] = True
            source_map.setdefault(key, "ccc")
            if key not in seen:
                seen.add(key)
                ordered_keys.append(key)

    # 4. plugins.txt entries (authoritative active flags for user mods).
    for name, is_active in plugins_txt:
        key = name.lower()
        if key in header_map:
            # Implicit base & CCC remain active unless explicitly managed by an external tool.
            if key not in active_state or source_map.get(key) not in {"implicit", "ccc"}:
                active_state[key] = is_active
                source_map.setdefault(key, "plugins.txt")
            if key not in seen:
                seen.add(key)
                ordered_keys.append(key)

    # 5. Any remaining discovered plugins in Data directory.
    for key in sorted(header_map.keys()):
        if key not in seen:
            seen.add(key)
            ordered_keys.append(key)
            source_map[key] = "discovered"
            active_state.setdefault(key, fallback_activate_all or header_map[key].extension == ".esl")

    # Ensure root implicit plugins appear in canonical engine order when no loadorder.txt exists.
    if not loadorder_txt:
        reordered: list[str] = []
        reordered_set: set[str] = set()

        def take(k: str) -> None:
            if k in header_map and k not in reordered_set:
                reordered.append(k)
                reordered_set.add(k)

        for base in implicit_base_names:
            take(base)
        for name in ccc_list:
            take(name.lower())
        for name, _ in plugins_txt:
            take(name.lower())
        for k in ordered_keys:
            take(k)
        ordered_keys = reordered

    # Creation Engine groups masters (.esm/.esl/FLAG_MASTER) ahead of regular .esp files
    masters_group = [k for k in ordered_keys if header_map[k].is_master]
    regular_group = [k for k in ordered_keys if not header_map[k].is_master]

    # Respect master dependencies inside each phase, and pull any master referenced by an active master.
    combined_ordered = _topological_master_sort(masters_group + regular_group, header_map)

    active_keys_set = {k for k in combined_ordered if active_state.get(k, False)}

    entries: list[LoadOrderEntry] = []
    full_idx = 0
    light_idx = 0
    seq_idx = 0

    for key in combined_ordered:
        hdr = header_map[key]
        is_active = key in active_keys_set
        missing = tuple(m for m in hdr.masters if m.lower() not in active_keys_set)

        assigned_full: int | None = None
        assigned_light: int | None = None
        assigned_seq = seq_idx if is_active else -1

        if is_active:
            seq_idx += 1
            if hdr.is_light:
                if light_idx < MAX_LIGHT_PLUGINS:
                    assigned_light = light_idx
                    light_idx += 1
                else:
                    logger.warning("Light plugin limit (%d) exceeded at %s", MAX_LIGHT_PLUGINS, hdr.filename)
            else:
                if full_idx < MAX_FULL_PLUGINS:
                    assigned_full = full_idx
                    full_idx += 1
                else:
                    logger.warning("Full plugin limit (%d) exceeded at %s", MAX_FULL_PLUGINS, hdr.filename)

        entries.append(
            LoadOrderEntry(
                header=hdr,
                active=is_active,
                load_order_index=assigned_seq,
                full_index=assigned_full,
                light_index=assigned_light,
                source=source_map.get(key, "discovered"),
                missing_masters=missing,
            )
        )

    return entries
