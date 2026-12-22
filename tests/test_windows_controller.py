"""Tests for WindowsInputController dry-run, missing window handling, and CommandQueue history."""

from __future__ import annotations

from pathlib import Path

from commands.command_models import AddItemCommand, ExecutionStatus
from commands.command_queue import CommandQueue
from commands.windows_controller import WindowsInputController
from core.config import AppConfig
from database.repository import DatabaseRepository


def test_dry_run_and_missing_window_failure(tmp_path: Path) -> None:
    cfg = AppConfig(
        target_window_title_filter="__DefinitelyNonExistentSkyrimWindow__",
        target_process_names=["__nonexistent__.exe"],
        dry_run=False,
    )
    repo = DatabaseRepository(tmp_path / "hist.db")
    ctrl = WindowsInputController(cfg)
    queue = CommandQueue(cfg, repo, ctrl)

    # Dry run validates & records history cleanly without touching any window
    r_dry = queue.execute_single(AddItemCommand(form_id="00012EB7", quantity=2, item_name="Test Sword"), dry_run=True)
    assert r_dry.status == ExecutionStatus.VALIDATED
    assert r_dry.target_window == "DRY RUN"

    # Real dispatch with no running Skyrim window must fail safely (never send elsewhere)
    r_fail = queue.execute_single(AddItemCommand(form_id="00012EB7", quantity=2, item_name="Test Sword"), dry_run=False)
    assert r_fail.status == ExecutionStatus.FAILED
    assert "No running Skyrim process window" in r_fail.error_message

    history = repo.get_history()
    assert len(history) == 2
    repo.close()


def test_win32_input_struct_size_on_windows() -> None:
    import ctypes
    import sys
    from commands.windows_controller import INPUT

    if sys.platform == "win32":
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        assert ctypes.sizeof(INPUT) == expected, f"Expected INPUT size {expected}, got {ctypes.sizeof(INPUT)}"


def test_auto_detect_does_not_match_explorer_window() -> None:
    from commands.windows_controller import list_windows

    matches = list_windows(
        title_filter="Skyrim",
        process_names=["SkyrimSE.exe", "SkyrimAE.exe", "Skyrim.exe"],
        strict_process_match=True,
    )
    for w in matches:
        assert w.process_name.lower() != "explorer.exe"


def test_elevation_helpers_return_bool() -> None:
    import os
    from commands.windows_controller import is_current_process_elevated, is_process_elevated

    assert isinstance(is_current_process_elevated(), bool)
    res = is_process_elevated(os.getpid())
    assert res is None or isinstance(res, bool)


