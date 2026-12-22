"""Main PySide6 desktop window connecting sidebar navigation, queue dock, workers, and services."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import BaseCommand, ExecutionStatus
from commands.command_queue import CommandQueue
from commands.hotkey_manager import GlobalHotkeyManager
from commands.windows_controller import WindowsInputController
from core.config import ConfigManager
from core.paths import APP_NAME, APP_VERSION, get_skyrim_saves_dir
from database.indexing_service import IndexingService
from database.models import IndexSummary
from database.repository import DatabaseRepository
from services.game_detection import GameDetectionService
from services.history_service import HistoryService
from services.item_search import ItemSearchService
from services.mock_data_service import create_mock_skyrim_fixture
from services.preset_service import PresetService
from services.save_watcher import SaveWatcherService
from ui.alchemy_page import AlchemyPage
from ui.armour_page import ArmourPage
from ui.character_page import CharacterPage
from ui.dashboard import DashboardPage
from ui.history_page import HistoryPage
from ui.icons import make_app_pixmap, make_nav_icon
from ui.inventory_page import InventoryPage
from ui.npcs_page import NpcsPage
from ui.overlay_window import OverlayWindow
from ui.presets_page import PresetsPage
from ui.scripts_page import ScriptsPage
from ui.settings_page import SettingsPage
from ui.skills_page import SkillsPage
from ui.spells_page import SpellsPage
from ui.theme import PALETTE
from ui.weapons_page import BowsAmmoPage, WeaponsPage
from ui.world_page import WorldPage

logger = logging.getLogger(__name__)


class IndexWorker(QThread):
    progress = Signal(int, str)
    finished_summary = Signal(object)  # IndexSummary

    def __init__(
        self,
        indexing_service: IndexingService,
        installation,
        force_full: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.indexing_service = indexing_service
        self.installation = installation
        self.force_full = force_full

    def run(self) -> None:
        summary = self.indexing_service.index_installation(
            installation=self.installation,
            force_full=self.force_full,
            progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
        )
        self.finished_summary.emit(summary)


class QueueExecutionWorker(QThread):
    progress = Signal(int, int, str)
    completed = Signal(list)

    def __init__(
        self,
        command_queue: CommandQueue,
        dry_run: bool,
        commands: list[BaseCommand] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.command_queue = command_queue
        self.dry_run = dry_run
        self.commands = commands

    def run(self) -> None:
        if self.commands is not None:
            results = []
            total = len(self.commands)
            for idx, cmd in enumerate(self.commands, start=1):
                if self.isInterruptionRequested():
                    break
                qc = self.command_queue.execute_single(cmd, dry_run=self.dry_run)
                results.append(qc)
                self.progress.emit(idx, total, f"{qc.command_text} [{qc.status.value}]")
            self.completed.emit(results)
        else:
            results = self.command_queue.execute_all(
                dry_run=self.dry_run,
                progress_cb=lambda i, t, qc: self.progress.emit(i, t, f"{qc.command_text} [{qc.status.value}]"),
            )
            self.completed.emit(results)


class MainWindow(QMainWindow):
    def __init__(
        self,
        config_manager: ConfigManager,
        repository: DatabaseRepository,
        detection_service: GameDetectionService,
        controller: WindowsInputController,
    ) -> None:
        super().__init__()
        self.config_manager = config_manager
        self.config = config_manager.config
        self.repository = repository
        self.detection_service = detection_service
        self.controller = controller

        self.search_service = ItemSearchService(repository)
        self.history_service = HistoryService(repository)
        self.preset_service = PresetService(repository)
        self.save_watcher = SaveWatcherService(self._resolve_saves_dir())
        self.command_queue = CommandQueue(self.config, repository, controller)
        self._index_worker: IndexWorker | None = None
        self._exec_worker: QueueExecutionWorker | None = None
        self._mock_temp_dir: tempfile.TemporaryDirectory | None = None

        self.setWindowTitle(f"{APP_NAME}  v{APP_VERSION}")
        self.setWindowIcon(QIcon(make_app_pixmap(64)))
        self.resize(self.config.window_width, self.config.window_height)

        self.overlay_window = OverlayWindow(
            self.config, self.search_service, self.history_service, preset_service=self.preset_service
        )
        self.overlay_window.execute_commands_requested.connect(self._execute_commands_now)
        self.overlay_window.open_main_requested.connect(self._bring_main_to_front)

        self.hotkey_manager = GlobalHotkeyManager(QApplication.instance(), self.overlay_window.toggle_overlay)

        self._build_ui()
        self._connect_signals()
        self._register_overlay_hotkey()
        self.refresh_detection()
        self._refresh_all_pages()
        self._poll_save_snapshot(force=True)

        # Lightweight 2-second mtime watcher: reads disk only after Skyrim writes a new save (F5/auto/manual).
        self._save_timer = QTimer(self)
        self._save_timer.setInterval(2000)
        self._save_timer.timeout.connect(lambda: self._poll_save_snapshot(force=False))
        self._save_timer.start()

        # If starting in mock mode and DB is empty, build synthetic fixture automatically.
        if self.config.mock_mode and int(self.repository.get_meta("record_count", "0") or 0) == 0:
            self.start_indexing(force_full=True)

        # Schedule optional startup Launch Profile once the main window is shown.
        if self.config.auto_run_startup_preset and self.config.startup_preset_name.strip():
            QTimer.singleShot(1400, self._maybe_auto_run_startup_profile)

    def _build_ui(self) -> None:
        central = QWidget()
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(232)
        slay = QVBoxLayout(sidebar)
        slay.setContentsMargins(10, 14, 10, 12)
        slay.setSpacing(10)

        brand = QHBoxLayout()
        emblem = QLabel()
        emblem.setPixmap(make_app_pixmap(34))
        brand.addWidget(emblem)
        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        app_lbl = QLabel("DRAGONBORN")
        app_lbl.setObjectName("AppTitle")
        sub_lbl = QLabel("CONTROL CENTER")
        sub_lbl.setStyleSheet(f"color: {PALETTE['text_faint']}; font-size: 10px; letter-spacing: 1.5px;")
        title_col.addWidget(app_lbl)
        title_col.addWidget(sub_lbl)
        brand.addLayout(title_col)
        brand.addStretch(1)
        slay.addLayout(brand)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("NavList")
        self.nav_list.setIconSize(QSize(18, 18))

        self.pages_stack = QStackedWidget()

        self.dashboard_page = DashboardPage()
        self.presets_page = PresetsPage(self.config_manager, self.preset_service)
        self.weapons_page = WeaponsPage(self.search_service)
        self.bows_page = BowsAmmoPage(self.search_service)
        self.armour_page = ArmourPage(self.search_service)
        self.inventory_page = InventoryPage(self.search_service)
        self.alchemy_page = AlchemyPage(self.search_service)
        self.character_page = CharacterPage(self.config, self.preset_service)
        self.skills_page = SkillsPage(self.config, self.search_service)
        self.spells_page = SpellsPage(self.search_service)
        self.npcs_page = NpcsPage(self.search_service)
        self.world_page = WorldPage(self.search_service)
        self.scripts_page = ScriptsPage(self.config, self.repository)
        self.history_page = HistoryPage(self.history_service)
        self.settings_page = SettingsPage(self.config_manager, self.controller, self.repository)

        nav_items = [
            ("Dashboard", "dashboard", self.dashboard_page),
            ("Presets & Profiles", "presets", self.presets_page),
            ("Weapons", "sword", self.weapons_page),
            ("Bows & Ammo", "bow", self.bows_page),
            ("Armour & Shields", "shield", self.armour_page),
            ("Inventory", "inventory", self.inventory_page),
            ("Alchemy", "alchemy", self.alchemy_page),
            ("Character", "character", self.character_page),
            ("Skills & Perks", "skills", self.skills_page),
            ("Spells & Shouts", "spells", self.spells_page),
            ("NPCs", "npcs", self.npcs_page),
            ("World & Teleport", "world", self.world_page),
            ("Custom Commands", "scripts", self.scripts_page),
            ("Automation History", "history", self.history_page),
            ("Settings", "settings", self.settings_page),
        ]
        for label, icon_kind, widget in nav_items:
            item = QListWidgetItem(make_nav_icon(icon_kind), label)
            self.nav_list.addItem(item)
            self.pages_stack.addWidget(widget)

        self.nav_list.currentRowChanged.connect(self.pages_stack.setCurrentIndex)
        self.nav_list.setCurrentRow(0)
        slay.addWidget(self.nav_list, stretch=1)

        self.overlay_btn = QPushButton(f"Toggle Overlay ({self.config.overlay_hotkey_label})")
        self.overlay_btn.setObjectName("PrimaryButton")
        self.overlay_btn.setToolTip("Open floating overlay over Skyrim (Borderless Windowed / Windowed mode).")
        self.overlay_btn.clicked.connect(self.overlay_window.toggle_overlay)
        slay.addWidget(self.overlay_btn)

        ver_lbl = QLabel(f"v{APP_VERSION} • Standalone • No SKSE")
        ver_lbl.setStyleSheet(f"color: {PALETTE['text_faint']}; font-size: 11px; padding-left: 4px;")
        slay.addWidget(ver_lbl)
        outer.addWidget(sidebar)

        # Right content + bottom queue bar
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(0, 0, 0, 0)
        rlay.setSpacing(0)
        rlay.addWidget(self.pages_stack, stretch=1)

        queue_panel = QFrame()
        queue_panel.setObjectName("QueuePanel")
        qlay = QHBoxLayout(queue_panel)
        qlay.setContentsMargins(14, 8, 14, 8)
        qlay.setSpacing(10)

        self.queue_summary_lbl = QLabel("Queue: 0 commands")
        self.queue_summary_lbl.setStyleSheet(f"color: {PALETTE['gold_bright']}; font-weight: 600;")
        qlay.addWidget(self.queue_summary_lbl)

        self.dry_run_toggle = QCheckBox("Dry Run")
        self.dry_run_toggle.setChecked(self.config.dry_run)
        self.dry_run_toggle.toggled.connect(self._on_dry_run_toggled)
        qlay.addWidget(self.dry_run_toggle)

        qlay.addStretch(1)

        b_clear_q = QPushButton("Clear Queue")
        b_clear_q.clicked.connect(self._clear_queue)
        qlay.addWidget(b_clear_q)

        b_apply_q = QPushButton("Apply Queue")
        b_apply_q.setObjectName("PrimaryButton")
        b_apply_q.clicked.connect(self._execute_queue)
        qlay.addWidget(b_apply_q)

        rlay.addWidget(queue_panel)
        outer.addWidget(right, stretch=1)

        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready.")

    def _connect_signals(self) -> None:
        self.dashboard_page.refresh_detection_clicked.connect(self.refresh_detection)
        self.dashboard_page.scan_game_clicked.connect(self.start_indexing)
        self.dashboard_page.open_dir_clicked.connect(self._open_game_dir)
        self.dashboard_page.launch_skyrim_clicked.connect(self._launch_skyrim)
        self.dashboard_page.execute_queue_clicked.connect(self._execute_queue)
        self.dashboard_page.restart_admin_clicked.connect(self._restart_as_admin)
        self.dashboard_page.run_startup_profile_clicked.connect(self._run_startup_profile_manual)
        self.dashboard_page.refresh_save_clicked.connect(lambda: self._poll_save_snapshot(force=True))
        self.presets_page.presets_changed.connect(self._on_presets_changed)

        for page in (
            self.presets_page,
            self.weapons_page,
            self.bows_page,
            self.armour_page,
            self.inventory_page,
            self.alchemy_page,
            self.character_page,
            self.skills_page,
            self.spells_page,
            self.npcs_page,
            self.world_page,
        ):
            page.commands_queue.connect(self._enqueue_commands)
            page.commands_execute.connect(self._execute_commands_now)

        self.scripts_page.execute_script_requested.connect(self._execute_script_commands)
        self.scripts_page.stop_requested.connect(self._stop_execution)
        self.history_page.repeat_command_requested.connect(lambda cmd: self._execute_commands_now([cmd]))
        self.settings_page.settings_saved.connect(self._on_settings_saved)
        self.settings_page.mock_mode_toggled.connect(self._on_mock_mode_changed)

    def _on_dry_run_toggled(self, checked: bool) -> None:
        self.config.dry_run = checked
        self.config_manager.save(self.config)
        self.settings_page.dry_run_check.setChecked(checked)

    def _on_settings_saved(self) -> None:
        self.dry_run_toggle.setChecked(self.config.dry_run)
        self.overlay_btn.setText(f"Toggle Overlay ({self.config.overlay_hotkey_label})")
        self.overlay_window.refresh_header_hotkey()
        self._register_overlay_hotkey()
        self.save_watcher.set_saves_dir(self._resolve_saves_dir())
        self._poll_save_snapshot(force=True)
        self.refresh_detection()

    def _resolve_saves_dir(self) -> Path:
        if self.config.manual_saves_dir.strip():
            return Path(self.config.manual_saves_dir.strip()).expanduser()
        return get_skyrim_saves_dir()

    def _poll_save_snapshot(self, force: bool = False) -> None:
        if self.config.mock_mode:
            return
        snap = self.save_watcher.check_for_update(force=force)
        if snap is not None:
            self.dashboard_page.update_save_snapshot(snap)
            self.character_page.apply_save_snapshot(snap)
            self.skills_page.apply_save_snapshot(snap)
            self.overlay_window.apply_save_snapshot(snap)
            if force:
                self.statusBar().showMessage(
                    f"Loaded save '{snap.save_name}': {snap.player_name} Lvl {snap.player_level}, "
                    f"CW {snap.attributes.get('carryweight', 0):g}."
                )
        elif force and self.save_watcher.latest_snapshot is None:
            self.dashboard_page.update_save_snapshot(None)

    def _register_overlay_hotkey(self) -> None:
        if not self.config.overlay_enabled:
            self.hotkey_manager.unregister()
            return
        ok = self.hotkey_manager.register(self.config.overlay_hotkey_vk)
        if not ok and self.hotkey_manager.last_error:
            self.dashboard_page.append_log(f"WARN: {self.hotkey_manager.last_error}")

    def _bring_main_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _on_presets_changed(self) -> None:
        self.character_page.reload()
        if self.overlay_window.isVisible():
            self.overlay_window._reload_profiles()

    def _build_startup_profile_commands(self) -> tuple[str, list[BaseCommand]]:
        name = self.config.startup_preset_name.strip()
        if not name:
            return "", []
        preset = self.preset_service.get_preset(name)
        if preset is None:
            return name, []
        from commands.command_validator import CommandValidator

        validator = CommandValidator(
            max_quantity=self.config.max_quantity,
            allowlisted_commands=self.config.allowlisted_commands,
        )
        return name, self.preset_service.build_commands(preset, validator=validator)

    def _run_startup_profile_manual(self) -> None:
        name, cmds = self._build_startup_profile_commands()
        if not name:
            QMessageBox.information(
                self,
                "No Startup Profile",
                "Select a Startup Profile on the 'Presets & Profiles' page first.",
            )
            return
        if not cmds:
            QMessageBox.warning(self, "Profile Empty or Missing", f"No commands found for startup profile '{name}'.")
            return
        self._execute_commands_now(cmds)

    def _maybe_auto_run_startup_profile(self) -> None:
        name, cmds = self._build_startup_profile_commands()
        if not name or not cmds:
            return
        # Only auto-run if a running Skyrim process is actually found right now.
        if not self.config.dry_run and self.controller.resolve_target() is None:
            msg = f"Startup profile '{name}' skipped: Skyrim is not running yet (run it from Dashboard or F8 overlay)."
            self.statusBar().showMessage(msg)
            self.dashboard_page.append_log(msg)
            return
        self.dashboard_page.append_log(f"Auto-running startup profile '{name}' ({len(cmds)} commands)...")
        self._start_exec_worker(commands=cmds, dry_run=self.config.dry_run)

    def _on_mock_mode_changed(self, enabled: bool) -> None:
        QMessageBox.information(
            self,
            "Restart Recommended",
            f"Mock Dev Mode {'enabled' if enabled else 'disabled'}. "
            "Restart the application to switch cleanly between the production and mock SQLite databases.",
        )

    def refresh_detection(self) -> None:
        if self.config.mock_mode:
            if self._mock_temp_dir is None:
                self._mock_temp_dir = tempfile.TemporaryDirectory(prefix="dcc_mock_")
            install = create_mock_skyrim_fixture(Path(self._mock_temp_dir.name))
            self.detection_service.installation = install
        else:
            install = self.detection_service.refresh()

        self.dashboard_page.update_state(
            install=install,
            meta=self.repository.get_all_meta(),
            last_cmd=self.history_service.last_entry(),
            mock_mode=self.config.mock_mode,
        )
        msg = (
            "Mock Dev Mode active (synthetic binary fixture)."
            if self.config.mock_mode
            else (
                f"Detected Skyrim at {install.install_dir} ({install.active_plugin_count} active plugins)."
                if install.detected
                else "Skyrim installation not detected — configure path in Settings or enable Mock Mode."
            )
        )
        self.statusBar().showMessage(msg)

    def start_indexing(self, force_full: bool = False) -> None:
        if self._index_worker is not None and self._index_worker.isRunning():
            return
        install = self.detection_service.installation
        if not install.detected:
            self.refresh_detection()
            install = self.detection_service.installation
        if not install.detected:
            QMessageBox.warning(
                self,
                "Skyrim Not Detected",
                "Could not locate Skyrim's Data directory. Configure the path in Settings or enable Mock Mode.",
            )
            return

        svc = IndexingService(
            repository=self.repository,
            language=self.config.language,
            parser_backend=self.config.parser_backend,
        )
        self.dashboard_page.btn_scan.setEnabled(False)
        self.dashboard_page.append_log(f"Starting {'full' if force_full else 'incremental'} scan...")
        self._index_worker = IndexWorker(svc, install, force_full=force_full, parent=self)
        self._index_worker.progress.connect(self.dashboard_page.set_progress)
        self._index_worker.finished_summary.connect(self._on_indexing_finished)
        self._index_worker.start()

    def _on_indexing_finished(self, summary: IndexSummary) -> None:
        self.dashboard_page.btn_scan.setEnabled(True)
        self.dashboard_page.append_log(
            f"Index complete ({summary.mode}): {summary.records_indexed:,} records, "
            f"{summary.plugins_parsed} plugins parsed, {summary.plugins_failed} failed, "
            f"{summary.unresolved_records} unresolved ({summary.duration_seconds:.2f}s)."
        )
        for err in summary.errors[:10]:
            self.dashboard_page.append_log(f"ERROR: {err}")
        for warn in summary.warnings[:10]:
            self.dashboard_page.append_log(f"WARN: {warn}")

        self.dashboard_page.update_state(
            install=self.detection_service.installation,
            meta=self.repository.get_all_meta(),
            last_cmd=self.history_service.last_entry(),
            mock_mode=self.config.mock_mode,
        )
        self._refresh_all_pages()
        self.settings_page.reload_diagnostics()
        self.statusBar().showMessage(
            f"Indexed {summary.records_indexed:,} records from {summary.plugins_parsed} plugins."
        )

    def _refresh_all_pages(self) -> None:
        self.presets_page.reload()
        self.weapons_page.reload()
        self.bows_page.reload()
        self.armour_page.reload()
        self.inventory_page.reload()
        self.alchemy_page.reload()
        self.character_page.reload()
        self.skills_page.reload()
        self.spells_page.reload()
        self.npcs_page.reload()
        self.world_page.reload()
        self.history_page.reload()
        self.scripts_page.reload()

    def _open_game_dir(self) -> None:
        ok, msg = self.detection_service.open_game_directory()
        if not ok:
            QMessageBox.warning(self, "Open Directory", msg)

    def _launch_skyrim(self) -> None:
        ok, msg = self.detection_service.launch_skyrim()
        self.statusBar().showMessage(msg)
        if not ok:
            QMessageBox.warning(self, "Launch Skyrim", msg)

    def _restart_as_admin(self) -> None:
        import ctypes
        import sys
        from commands.windows_controller import is_current_process_elevated

        if sys.platform != "win32":
            return
        if is_current_process_elevated():
            QMessageBox.information(self, "Already Elevated", "Dragonborn Control Center is already running as Administrator.")
            return
        try:
            exe = sys.executable
            params = " ".join(f'"{a}"' for a in sys.argv[1:]) if getattr(sys, "frozen", False) else f'"{sys.argv[0]}"'
            res = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
            if int(res) > 32:
                self.close()
            else:
                QMessageBox.warning(self, "Elevation Cancelled", "Windows UAC elevation was cancelled or declined.")
        except Exception as exc:
            QMessageBox.warning(self, "Restart as Admin", f"Failed to request elevation: {exc}")

    def _update_queue_label(self) -> None:
        cnt = self.command_queue.count()
        self.queue_summary_lbl.setText(f"Queue: {cnt} command{'s' if cnt != 1 else ''}")

    def _enqueue_commands(self, cmds: list[BaseCommand]) -> None:
        added = self.command_queue.enqueue_many(cmds)
        failed = [q for q in added if q.status == ExecutionStatus.FAILED]
        self._update_queue_label()
        if failed:
            QMessageBox.warning(
                self,
                "Validation Issue",
                f"{len(failed)} command(s) failed validation:\n{failed[0].error_message}",
            )
        else:
            self.statusBar().showMessage(f"Queued {len(added)} validated command(s).")

    def _clear_queue(self) -> None:
        self.command_queue.clear()
        self._update_queue_label()
        self.statusBar().showMessage("Command queue cleared.")

    def _confirm_batch(self, count: int) -> bool:
        if count <= 1 or not self.config.confirm_multi_command or self.config.dry_run:
            return True
        resp = QMessageBox.question(
            self,
            "Confirm Batch Execution",
            f"Send {count} commands sequentially to Skyrim's developer console?",
        )
        return resp == QMessageBox.StandardButton.Yes

    def _execute_queue(self) -> None:
        cnt = self.command_queue.count()
        if cnt == 0:
            self.statusBar().showMessage("Command queue is empty.")
            return
        if not self._confirm_batch(cnt):
            return
        self._start_exec_worker(commands=None, dry_run=self.config.dry_run)

    def _execute_commands_now(self, cmds: list[BaseCommand]) -> None:
        if not cmds:
            return
        if not self.config.dry_run and any(c.requires_confirmation for c in cmds):
            resp = QMessageBox.question(
                self,
                "Confirm Advanced Command",
                f"Execute {len(cmds)} advanced command(s) (e.g., spawn/teleport)?",
            )
            if resp != QMessageBox.StandardButton.Yes:
                return
        elif not self._confirm_batch(len(cmds)):
            return
        self._start_exec_worker(commands=cmds, dry_run=self.config.dry_run)

    def _execute_script_commands(self, cmds: list[BaseCommand], dry_run: bool) -> None:
        self._start_exec_worker(commands=cmds, dry_run=dry_run or self.config.dry_run)

    def _start_exec_worker(self, commands: list[BaseCommand] | None, dry_run: bool) -> None:
        if self._exec_worker is not None and self._exec_worker.isRunning():
            self.statusBar().showMessage("Another execution batch is currently running.")
            return
        self._exec_worker = QueueExecutionWorker(
            self.command_queue, dry_run=dry_run, commands=commands, parent=self
        )
        self._exec_worker.progress.connect(self._on_exec_progress)
        self._exec_worker.completed.connect(self._on_exec_completed)
        self._exec_worker.start()

    def _on_exec_progress(self, idx: int, total: int, msg: str) -> None:
        self.scripts_page.set_progress(idx, total)
        self.statusBar().showMessage(f"[{idx}/{total}] {msg}")

    def _on_exec_completed(self, results: list) -> None:
        self._update_queue_label()
        self.history_page.reload()
        self.dashboard_page.update_state(
            install=self.detection_service.installation,
            meta=self.repository.get_all_meta(),
            last_cmd=self.history_service.last_entry(),
            mock_mode=self.config.mock_mode,
        )
        failed = sum(1 for r in results if r.status == ExecutionStatus.FAILED)
        unconf = sum(1 for r in results if r.status == ExecutionStatus.UNCONFIRMED)
        dry = sum(1 for r in results if r.dry_run and r.status == ExecutionStatus.VALIDATED)
        if dry:
            summary = f"Dry run validated {dry} command(s) ({failed} failed)."
        else:
            summary = f"Processed {len(results)} command(s): {unconf} unconfirmed (sent), {failed} failed."
        self.statusBar().showMessage(summary)
        if failed and results:
            first_err = next((r.error_message for r in results if r.status == ExecutionStatus.FAILED), "")
            if first_err:
                self.dashboard_page.append_log(f"EXEC FAILED: {first_err}")
                QMessageBox.warning(self, "Command Dispatch Failed", first_err)

    def _stop_execution(self) -> None:
        self.command_queue.request_stop()
        if self._exec_worker is not None and self._exec_worker.isRunning():
            self._exec_worker.requestInterruption()
        self.statusBar().showMessage("Execution stop requested.")

    def closeEvent(self, event) -> None:
        self.hotkey_manager.unregister()
        self.overlay_window.close()
        self.config.window_width = self.width()
        self.config.window_height = self.height()
        self.config_manager.save(self.config)
        if self._mock_temp_dir is not None:
            try:
                self._mock_temp_dir.cleanup()
            except Exception:
                pass
        self.repository.close()
        super().closeEvent(event)
