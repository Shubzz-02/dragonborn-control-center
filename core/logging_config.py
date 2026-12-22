"""Structured rotating file logging and crash reporting."""

from __future__ import annotations

import logging
import sys
import traceback
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

from core.paths import get_logs_dir

_CONFIGURED = False


def setup_logging(level: int = logging.INFO) -> Path:
    """Configure application logging with rotating file handler."""
    global _CONFIGURED
    logs_dir = get_logs_dir()
    log_file = logs_dir / "dragonborn_control_center.log"

    if _CONFIGURED:
        return log_file

    root = logging.getLogger()
    root.setLevel(level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(level)
    root.addHandler(file_handler)

    if sys.stderr is not None:
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setFormatter(formatter)
        console_handler.setLevel(logging.WARNING)
        root.addHandler(console_handler)

    _CONFIGURED = True
    return log_file


def write_crash_report(exc_type: type[BaseException], exc_value: BaseException, exc_tb: object) -> Path:
    """Persist an unhandled exception crash report in the logs directory."""
    logs_dir = get_logs_dir()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    crash_path = logs_dir / f"crash_{stamp}.txt"
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))  # type: ignore[arg-type]
    crash_path.write_text(text, encoding="utf-8")
    logging.getLogger("crash").critical("Unhandled exception:\n%s", text)
    return crash_path
