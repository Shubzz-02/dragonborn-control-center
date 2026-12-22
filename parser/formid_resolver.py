"""Exact FormID resolution across full plugins (00..FD) and light plugins (FE000..FEFFF)."""

from __future__ import annotations

from dataclasses import dataclass

from discovery.models import LoadOrderEntry


@dataclass(frozen=True)
class FormIdResolution:
    """Result of resolving a plugin-local raw FormID against the active load order."""

    original_form_id: str
    resolved_form_id: str
    resolved: bool
    owning_plugin: str
    load_order_prefix: str
    note: str = ""


class FormIdResolver:
    """Resolves raw plugin FormIDs using each plugin's MAST table and active load order."""

    def __init__(self, load_order: list[LoadOrderEntry]) -> None:
        self._by_name: dict[str, LoadOrderEntry] = {
            entry.header.filename.lower(): entry for entry in load_order
        }

    def get_entry(self, plugin_name: str) -> LoadOrderEntry | None:
        return self._by_name.get(plugin_name.lower())

    def resolve(self, source_plugin: str, raw_form_id: int) -> FormIdResolution:
        original_hex = f"{raw_form_id & 0xFFFFFFFF:08X}"
        src_entry = self._by_name.get(source_plugin.lower())
        if src_entry is None:
            return FormIdResolution(
                original_form_id=original_hex,
                resolved_form_id="",
                resolved=False,
                owning_plugin=source_plugin,
                load_order_prefix="--",
                note=f"Source plugin '{source_plugin}' not found in load order.",
            )

        masters = src_entry.header.masters
        master_slot = (raw_form_id >> 24) & 0xFF

        if master_slot < len(masters):
            # Reference or override belonging to one of this plugin's declared masters.
            master_name = masters[master_slot]
            target_entry = self._by_name.get(master_name.lower())
            if target_entry is None or not target_entry.active:
                return FormIdResolution(
                    original_form_id=original_hex,
                    resolved_form_id="",
                    resolved=False,
                    owning_plugin=master_name,
                    load_order_prefix="--",
                    note=f"Master plugin '{master_name}' is missing or inactive.",
                )
        else:
            # Record defined by the source plugin itself.
            target_entry = src_entry
            if not target_entry.active:
                return FormIdResolution(
                    original_form_id=original_hex,
                    resolved_form_id="",
                    resolved=False,
                    owning_plugin=source_plugin,
                    load_order_prefix="--",
                    note=f"Plugin '{source_plugin}' is inactive.",
                )

        if target_entry.header.is_light:
            if target_entry.light_index is None:
                return FormIdResolution(
                    original_form_id=original_hex,
                    resolved_form_id="",
                    resolved=False,
                    owning_plugin=target_entry.header.filename,
                    load_order_prefix="--",
                    note="Light plugin has no assigned FE slot (limit exceeded).",
                )
            obj_id = raw_form_id & 0x00FFFFFF
            # Valid light plugin object IDs fit in 12 bits (0x000..0xFFF).
            if obj_id > 0x0FFF:
                return FormIdResolution(
                    original_form_id=original_hex,
                    resolved_form_id="",
                    resolved=False,
                    owning_plugin=target_entry.header.filename,
                    load_order_prefix=f"FE{target_entry.light_index:03X}",
                    note=(
                        f"Object ID 0x{obj_id:06X} exceeds ESL 12-bit range (0x000..0xFFF) "
                        f"in light plugin '{target_entry.header.filename}'."
                    ),
                )
            resolved_int = 0xFE000000 | ((target_entry.light_index & 0xFFF) << 12) | (obj_id & 0xFFF)
            return FormIdResolution(
                original_form_id=original_hex,
                resolved_form_id=f"{resolved_int:08X}",
                resolved=True,
                owning_plugin=target_entry.header.filename,
                load_order_prefix=f"FE{target_entry.light_index:03X}",
            )

        # Full plugin (0x00..0xFD)
        if target_entry.full_index is None:
            return FormIdResolution(
                original_form_id=original_hex,
                resolved_form_id="",
                resolved=False,
                owning_plugin=target_entry.header.filename,
                load_order_prefix="--",
                note="Full plugin has no assigned load-order slot (limit exceeded).",
            )
        obj_id = raw_form_id & 0x00FFFFFF
        resolved_int = ((target_entry.full_index & 0xFF) << 24) | obj_id
        return FormIdResolution(
            original_form_id=original_hex,
            resolved_form_id=f"{resolved_int:08X}",
            resolved=True,
            owning_plugin=target_entry.header.filename,
            load_order_prefix=f"{target_entry.full_index:02X}",
        )
