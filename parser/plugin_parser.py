"""Pluggable plugin parser interface supporting pure_python and optional bethkit detection."""

from __future__ import annotations

import logging
from pathlib import Path

from parser.bsa_reader import BSAArchiveCache
from parser.models import PluginParseResult
from parser.strings_reader import LocalizedStringStore, load_loose_strings
from parser.tes4_binary_parser import parse_plugin_pure_python

logger = logging.getLogger(__name__)


def is_bethkit_available() -> bool:
    """Return True if the optional Rust-backed `bethkit` library is importable."""
    try:
        import bethkit  # noqa: F401
        return True
    except Exception:
        return False


def get_available_backends() -> list[str]:
    backends = ["pure_python"]
    if is_bethkit_available():
        backends.append("bethkit")
    return backends


class PluginParser:
    """High-level plugin parser with localized string lookup (loose + BSA v105)."""

    def __init__(
        self,
        data_dir: Path | None = None,
        language: str = "English",
        backend: str = "auto",
    ) -> None:
        self.data_dir = data_dir
        self.language = language
        self.requested_backend = backend
        self.active_backend = self._select_backend(backend)
        self._bsa_cache = BSAArchiveCache(data_dir) if data_dir else None

    @staticmethod
    def _select_backend(requested: str) -> str:
        # Both 'auto' and 'pure_python' currently execute our spec-compliant pure-Python
        # TES4/BSA v105 reader so PyInstaller builds and localized extraction stay deterministic
        # across all Skyrim SE/AE plugins and third-party mods; `bethkit` availability is tracked
        # for diagnostics and future opt-in inspection.
        if requested == "bethkit" and is_bethkit_available():
            return "bethkit_fallback_pure_python"
        return "pure_python"

    def load_strings(self, plugin_path: Path) -> LocalizedStringStore:
        if self.data_dir is None:
            return LocalizedStringStore()
        stem = plugin_path.stem
        loose = load_loose_strings(self.data_dir, stem, language=self.language)
        if not loose.is_empty:
            return loose
        if self._bsa_cache is not None:
            return self._bsa_cache.find_strings_for_plugin(stem, language=self.language)
        return LocalizedStringStore()

    def parse(self, plugin_path: Path, is_localized: bool = False) -> PluginParseResult:
        strings: LocalizedStringStore | None = None
        if is_localized:
            strings = self.load_strings(plugin_path)
        result = parse_plugin_pure_python(plugin_path, strings=strings)
        result.backend = self.active_backend
        return result
