"""Dynamic game-data indexing pipeline: Discovery -> Parse -> Resolve -> Normalize -> SQLite."""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from database.models import IndexSummary
from database.repository import DatabaseRepository
from discovery.load_order import resolve_load_order
from discovery.models import LoadOrderEntry, SkyrimInstallation
from discovery.plugin_discovery import discover_plugins
from parser.formid_resolver import FormIdResolver
from parser.models import RawRecord
from parser.plugin_parser import PluginParser
from parser.record_normalizer import normalize_records

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int, str], None]


def compute_load_order_hash(load_order: list[LoadOrderEntry]) -> str:
    """Compute a deterministic hash representing the active load order & file states."""
    h = hashlib.sha256()
    for entry in load_order:
        line = (
            f"{entry.header.filename.lower()}|{int(entry.active)}|{entry.prefix_display}|"
            f"{entry.header.file_size}|{entry.header.mtime_ns}|{entry.header.flags}\n"
        )
        h.update(line.encode("utf-8"))
    return h.hexdigest()


class IndexingService:
    """Runs first-time full scans, incremental change-detected scans, and forced rescans."""

    def __init__(
        self,
        repository: DatabaseRepository,
        language: str = "English",
        parser_backend: str = "auto",
    ) -> None:
        self.repository = repository
        self.language = language
        self.parser_backend = parser_backend

    def index_installation(
        self,
        installation: SkyrimInstallation,
        force_full: bool = False,
        fallback_activate_all: bool = False,
        progress_cb: ProgressCallback | None = None,
    ) -> IndexSummary:
        start = time.perf_counter()

        def emit(pct: int, msg: str) -> None:
            if progress_cb is not None:
                progress_cb(pct, msg)

        if not installation.detected or installation.data_dir is None:
            return IndexSummary(
                success=False,
                mode="full",
                errors=["Skyrim Data directory is not detected."],
            )

        data_dir: Path = installation.data_dir
        emit(5, f"Discovering plugins in {data_dir}...")
        headers, disc_errors = discover_plugins(data_dir)
        load_order = resolve_load_order(
            headers=headers,
            plugins_txt_path=installation.plugins_txt_path,
            loadorder_txt_path=installation.loadorder_txt_path,
            ccc_file_path=installation.ccc_file_path,
            fallback_activate_all=fallback_activate_all,
        )

        active_entries = [e for e in load_order if e.active]
        lo_hash = compute_load_order_hash(load_order)
        prev_hash = self.repository.get_meta("load_order_hash")
        prev_dir = self.repository.get_meta("skyrim_dir")
        current_dir = str(installation.install_dir or data_dir)

        if not force_full and prev_hash == lo_hash and prev_dir == current_dir and prev_hash != "":
            emit(100, "Index is up to date (no plugin or load-order changes detected).")
            return IndexSummary(
                success=True,
                mode="up_to_date",
                plugins_total=len(load_order),
                plugins_active=len(active_entries),
                records_indexed=int(self.repository.get_meta("record_count", "0") or 0),
                unresolved_records=int(self.repository.get_meta("unresolved_count", "0") or 0),
                duration_seconds=round(time.perf_counter() - start, 3),
                load_order_hash=lo_hash,
            )

        mode = "full" if (force_full or not prev_hash) else "incremental"
        parser = PluginParser(
            data_dir=data_dir,
            language=self.language,
            backend=self.parser_backend,
        )

        raw_by_plugin: list[tuple[LoadOrderEntry, list[RawRecord]]] = []
        plugin_rows: list[tuple[LoadOrderEntry, str, str, str, str]] = []
        errors_log: list[tuple[str, str, str]] = [
            ("<discovery>", "error", msg) for msg in disc_errors
        ]
        summary_errors: list[str] = list(disc_errors)
        summary_warnings: list[str] = []
        parsed_count = 0
        failed_count = 0

        total_active = max(len(active_entries), 1)
        active_idx = 0

        for entry in load_order:
            if not entry.active:
                plugin_rows.append((entry, "", parser.active_backend, "inactive", ""))
                continue

            active_idx += 1
            pct = 10 + int((active_idx / total_active) * 65)
            emit(pct, f"Parsing [{entry.prefix_display}] {entry.header.filename} ({active_idx}/{len(active_entries)})...")

            if entry.missing_masters:
                warn = (
                    f"Plugin '{entry.header.filename}' has missing/inactive masters: "
                    + ", ".join(entry.missing_masters)
                )
                summary_warnings.append(warn)
                errors_log.append((entry.header.filename, "warning", warn))

            try:
                res = parser.parse(entry.header.path, is_localized=entry.header.is_localized)
                if res.error:
                    failed_count += 1
                    summary_errors.append(res.error)
                    errors_log.append((entry.header.filename, "error", res.error))
                    plugin_rows.append((entry, res.strings_source, res.backend, "error", res.error))
                    continue

                parsed_count += 1
                raw_by_plugin.append((entry, res.records))
                for w in res.warnings:
                    summary_warnings.append(w)
                    errors_log.append((entry.header.filename, "warning", w))
                plugin_rows.append((entry, res.strings_source, res.backend, "ok", ""))
            except Exception as exc:
                failed_count += 1
                msg = f"Unexpected failure parsing '{entry.header.filename}': {exc}"
                logger.exception(msg)
                summary_errors.append(msg)
                errors_log.append((entry.header.filename, "error", msg))
                plugin_rows.append((entry, "", parser.active_backend, "error", msg))

        emit(80, "Resolving FormIDs, keywords, magic effects, and overrides...")
        resolver = FormIdResolver(load_order)
        normalized = normalize_records(raw_by_plugin, resolver)
        unresolved_count = sum(1 for r in normalized if not r.resolved)

        emit(92, f"Writing {len(normalized):,} records to SQLite database...")
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta_updates = {
            "last_indexed_at": now_iso,
            "load_order_hash": lo_hash,
            "skyrim_dir": current_dir,
            "exe_version": installation.executable_version,
            "active_plugin_count": str(len(active_entries)),
            "total_plugin_count": str(len(load_order)),
            "record_count": str(len(normalized)),
            "unresolved_count": str(unresolved_count),
            "parser_backend": parser.active_backend,
            "anniversary_detected": "1" if installation.anniversary_content_detected else "0",
        }
        self.repository.replace_index(plugin_rows, normalized, errors_log, meta_updates)

        duration = round(time.perf_counter() - start, 3)
        emit(
            100,
            f"Indexed {len(normalized):,} records across {parsed_count} plugins in {duration:.2f}s.",
        )

        # Update counts on installation DTO
        installation.total_plugin_count = len(load_order)
        installation.active_plugin_count = len(active_entries)
        installation.light_plugin_count = sum(1 for e in active_entries if e.header.is_light)
        installation.full_plugin_count = sum(1 for e in active_entries if not e.header.is_light)

        return IndexSummary(
            success=True,
            mode=mode,
            plugins_total=len(load_order),
            plugins_active=len(active_entries),
            plugins_parsed=parsed_count,
            plugins_failed=failed_count,
            records_indexed=len(normalized),
            unresolved_records=unresolved_count,
            errors=summary_errors,
            warnings=summary_warnings,
            duration_seconds=duration,
            load_order_hash=lo_hash,
        )
