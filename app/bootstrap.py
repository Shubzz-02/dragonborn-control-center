"""Composition root wiring configuration, logging, SQLite, discovery, automation, and GUI."""

from __future__ import annotations

import argparse
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from commands.windows_controller import WindowsInputController
from core.config import ConfigManager
from core.logging_config import setup_logging, write_crash_report
from core.paths import APP_NAME, APP_VERSION, get_database_path
from database.repository import DatabaseRepository
from services.game_detection import GameDetectionService
from ui.main_window import MainWindow
from ui.theme import STYLESHEET


def _install_excepthook() -> None:
    def handle(exc_type, exc_value, exc_tb) -> None:
        crash_file = write_crash_report(exc_type, exc_value, exc_tb)
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(
                None,
                f"{APP_NAME} — Unexpected Error",
                f"An unexpected error occurred:\n{exc_value}\n\nCrash report saved to:\n{crash_file}",
            )

    sys.excepthook = handle


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="DragonbornControlCenter")
    parser.add_argument("--mock", action="store_true", help="Launch in Mock Dev Mode using synthetic binary fixtures")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {APP_VERSION}")
    args, qt_args = parser.parse_known_args(argv)

    setup_logging()
    _install_excepthook()

    config_manager = ConfigManager()
    if args.mock:
        config_manager.config.mock_mode = True

    db_path = get_database_path(mock_mode=config_manager.config.mock_mode)
    repository = DatabaseRepository(db_path)
    detection_service = GameDetectionService(config_manager.config)
    controller = WindowsInputController(config_manager.config)

    qt_app = QApplication([sys.argv[0], *qt_args])
    qt_app.setApplicationName(APP_NAME)
    qt_app.setApplicationVersion(APP_VERSION)
    qt_app.setStyleSheet(STYLESHEET)

    window = MainWindow(
        config_manager=config_manager,
        repository=repository,
        detection_service=detection_service,
        controller=controller,
    )
    window.show()
    return qt_app.exec()
