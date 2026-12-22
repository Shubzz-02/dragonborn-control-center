"""Lightweight read-only watcher that refreshes SaveSnapshot when Skyrim writes a save."""

from __future__ import annotations

import logging
from pathlib import Path

from parser.save_reader import SaveSnapshot, find_latest_save, read_save_snapshot

logger = logging.getLogger(__name__)


class SaveWatcherService:
    """Polls Skyrim's Saves directory cheaply via mtime/size and caches the latest SaveSnapshot."""

    def __init__(self, saves_dir: Path | None = None) -> None:
        self.saves_dir = saves_dir
        self.latest_snapshot: SaveSnapshot | None = None
        self._last_sig: tuple[str, int, int] | None = None
        self.last_error: str = ""

    def set_saves_dir(self, saves_dir: Path | None) -> None:
        if saves_dir != self.saves_dir:
            self.saves_dir = saves_dir
            self._last_sig = None

    def check_for_update(self, force: bool = False) -> SaveSnapshot | None:
        """Return a fresh SaveSnapshot if a newer/changed `.ess` exists, else None."""
        latest = find_latest_save(self.saves_dir)
        if latest is None:
            self.last_error = (
                f"No .ess saves found in {self.saves_dir}" if self.saves_dir else "Saves directory not configured."
            )
            return None
        try:
            st = latest.stat()
            sig = (str(latest), st.st_size, st.st_mtime_ns)
            if not force and sig == self._last_sig:
                return None
            # Wait for Skyrim to finish writing (avoid reading a 0-byte or half-flushed file).
            if st.st_size < 1024:
                return None
            snap = read_save_snapshot(latest)
            self._last_sig = sig
            self.latest_snapshot = snap
            self.last_error = ""
            return snap
        except Exception as exc:
            self.last_error = f"Could not read save '{latest.name}': {exc}"
            logger.debug(self.last_error)
            return None
