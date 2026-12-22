"""Dashboard page displaying detection status, index health, and quick actions."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from discovery.models import SkyrimInstallation
from ui.theme import PALETTE


def _stat_card(title: str, initial: str = "—") -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setObjectName("Card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(4)
    lbl = QLabel(title)
    lbl.setObjectName("StatLabel")
    val = QLabel(initial)
    val.setObjectName("StatValue")
    val.setWordWrap(True)
    lay.addWidget(lbl)
    lay.addWidget(val)
    return card, val


class DashboardPage(QWidget):
    refresh_detection_clicked = Signal()
    scan_game_clicked = Signal(bool)  # force_full
    open_dir_clicked = Signal()
    launch_skyrim_clicked = Signal()
    execute_queue_clicked = Signal()
    restart_admin_clicked = Signal()
    run_startup_profile_clicked = Signal()
    refresh_save_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(14)

        title = QLabel("Dragonborn Control Center")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Dynamic, standalone Skyrim Anniversary Edition companion — zero hardcoded game data."
        )
        subtitle.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(subtitle)

        # Stat cards grid
        grid = QGridLayout()
        grid.setSpacing(10)

        c1, self.val_detection = _stat_card("Detection Status")
        c2, self.val_version = _stat_card("Executable Version")
        c3, self.val_plugins = _stat_card("Active Plugins")
        c4, self.val_records = _stat_card("Indexed Records")
        c5, self.val_last_index = _stat_card("Last Successful Index")
        c6, self.val_db_status = _stat_card("Database Status")

        grid.addWidget(c1, 0, 0)
        grid.addWidget(c2, 0, 1)
        grid.addWidget(c3, 0, 2)
        grid.addWidget(c4, 1, 0)
        grid.addWidget(c5, 1, 1)
        grid.addWidget(c6, 1, 2)
        root.addLayout(grid)

        # Install path & last command cards
        info_card = QFrame()
        info_card.setObjectName("Card")
        info_lay = QGridLayout(info_card)
        info_lay.setContentsMargins(14, 12, 14, 12)
        info_lay.setSpacing(8)
        info_lay.addWidget(QLabel("Installation Directory:"), 0, 0)
        self.lbl_install_dir = QLabel("Not detected")
        self.lbl_install_dir.setStyleSheet(f"color: {PALETTE['gold_bright']};")
        self.lbl_install_dir.setTextInteractionFlags(self.lbl_install_dir.textInteractionFlags())
        info_lay.addWidget(self.lbl_install_dir, 0, 1)

        info_lay.addWidget(QLabel("Creation Club / AE:"), 1, 0)
        self.lbl_ae_status = QLabel("—")
        info_lay.addWidget(self.lbl_ae_status, 1, 1)

        info_lay.addWidget(QLabel("Last Command Execution:"), 2, 0)
        self.lbl_last_cmd = QLabel("None yet")
        info_lay.addWidget(self.lbl_last_cmd, 2, 1)

        info_lay.addWidget(QLabel("Latest Save Snapshot:"), 3, 0)
        self.lbl_save_snapshot = QLabel("No save loaded yet — press F5 (Quicksave) in Skyrim")
        self.lbl_save_snapshot.setStyleSheet(f"color: {PALETTE['text_muted']};")
        self.lbl_save_snapshot.setWordWrap(True)
        info_lay.addWidget(self.lbl_save_snapshot, 3, 1)
        info_lay.setColumnStretch(1, 1)
        root.addWidget(info_card)

        # Quick actions
        actions = QHBoxLayout()
        actions.setSpacing(8)

        btn_refresh = QPushButton("Refresh Game Detection")
        btn_refresh.clicked.connect(self.refresh_detection_clicked.emit)
        actions.addWidget(btn_refresh)

        self.btn_scan = QPushButton("Scan Game Data")
        self.btn_scan.setObjectName("PrimaryButton")
        self.btn_scan.clicked.connect(lambda: self.scan_game_clicked.emit(False))
        actions.addWidget(self.btn_scan)

        btn_full = QPushButton("Force Full Rescan")
        btn_full.clicked.connect(lambda: self.scan_game_clicked.emit(True))
        actions.addWidget(btn_full)

        btn_open_dir = QPushButton("Open Game Directory")
        btn_open_dir.clicked.connect(self.open_dir_clicked.emit)
        actions.addWidget(btn_open_dir)

        btn_launch = QPushButton("Open Skyrim")
        btn_launch.clicked.connect(self.launch_skyrim_clicked.emit)
        actions.addWidget(btn_launch)

        btn_exec = QPushButton("Execute Queue")
        btn_exec.clicked.connect(self.execute_queue_clicked.emit)
        actions.addWidget(btn_exec)

        self.btn_startup_profile = QPushButton("Run Startup Profile")
        self.btn_startup_profile.setToolTip("Apply the Launch Profile selected on the Presets page.")
        self.btn_startup_profile.clicked.connect(self.run_startup_profile_clicked.emit)
        actions.addWidget(self.btn_startup_profile)

        btn_ref_save = QPushButton("Refresh Save Stats")
        btn_ref_save.setToolTip("Re-read the newest .ess save file (updates whenever you press F5 / save in Skyrim).")
        btn_ref_save.clicked.connect(self.refresh_save_clicked.emit)
        actions.addWidget(btn_ref_save)

        self.btn_admin = QPushButton("Restart as Admin")
        self.btn_admin.setToolTip("Required only if Skyrim is running as Administrator (Windows UIPI).")
        self.btn_admin.clicked.connect(self.restart_admin_clicked.emit)
        actions.addWidget(self.btn_admin)

        actions.addStretch(1)
        root.addLayout(actions)

        # Index progress bar
        prog_box = QFrame()
        prog_box.setObjectName("Card")
        play = QVBoxLayout(prog_box)
        play.setContentsMargins(12, 10, 12, 10)
        self.progress_label = QLabel("Idle")
        self.progress_label.setObjectName("PageSubtitle")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        play.addWidget(self.progress_label)
        play.addWidget(self.progress_bar)
        root.addWidget(prog_box)

        # Status & warnings log
        log_lbl = QLabel("DIAGNOSTICS & WARNINGS")
        log_lbl.setObjectName("StatLabel")
        root.addWidget(log_lbl)
        self.diag_log = QTextEdit()
        self.diag_log.setReadOnly(True)
        self.diag_log.setPlaceholderText("Detection diagnostics, index results, and plugin warnings appear here.")
        root.addWidget(self.diag_log, stretch=1)

    def update_state(
        self,
        install: SkyrimInstallation,
        meta: dict[str, str],
        last_cmd: dict | None,
        mock_mode: bool = False,
    ) -> None:
        if mock_mode:
            self.val_detection.setText("Mock Dev Mode")
            self.val_detection.setStyleSheet(f"color: {PALETTE['info']}; font-size: 17px; font-weight: 600;")
        elif install.detected:
            self.val_detection.setText(f"Detected ({install.detection_source})")
            self.val_detection.setStyleSheet(f"color: {PALETTE['success']}; font-size: 17px; font-weight: 600;")
        else:
            self.val_detection.setText("Not Found")
            self.val_detection.setStyleSheet(f"color: {PALETTE['danger']}; font-size: 17px; font-weight: 600;")

        self.val_version.setText(install.executable_version or meta.get("exe_version") or "Unknown")
        active = install.active_plugin_count or int(meta.get("active_plugin_count", "0") or 0)
        total = install.total_plugin_count or int(meta.get("total_plugin_count", "0") or 0)
        self.val_plugins.setText(f"{active} active / {total} total")

        rec_count = int(meta.get("record_count", "0") or 0)
        unresolved = int(meta.get("unresolved_count", "0") or 0)
        self.val_records.setText(f"{rec_count:,} ({unresolved:,} unresolved)" if unresolved else f"{rec_count:,}")

        self.val_last_index.setText(meta.get("last_indexed_at") or "Never")
        backend = meta.get("parser_backend") or "ready"
        self.val_db_status.setText(f"Online ({backend})" if rec_count else "Empty (Scan Needed)")

        self.lbl_install_dir.setText(str(install.install_dir) if install.install_dir else "Not detected")
        if install.creation_club_plugins:
            self.lbl_ae_status.setText(f"{len(install.creation_club_plugins)} Creation Club / AE plugins discovered")
        else:
            self.lbl_ae_status.setText("None discovered" if not mock_mode else "Mock fixture active")

        if last_cmd:
            self.lbl_last_cmd.setText(
                f"{last_cmd['command_text']}  [{last_cmd['status']}]  ({last_cmd['timestamp']})"
            )
        else:
            self.lbl_last_cmd.setText("None yet")

        if install.warnings:
            self.diag_log.setPlainText("\n".join(f"WARNING: {w}" for w in install.warnings))

    def set_progress(self, pct: int, message: str) -> None:
        self.progress_bar.setValue(max(0, min(100, pct)))
        self.progress_label.setText(message)

    def update_save_snapshot(self, snap) -> None:
        if snap is None:
            self.lbl_save_snapshot.setText("No .ess save found yet — press F5 (Quicksave) in Skyrim.")
            self.lbl_save_snapshot.setStyleSheet(f"color: {PALETTE['text_muted']};")
            return
        attrs = snap.attributes
        parts = [f"{snap.player_name} (Lvl {snap.player_level}, {snap.player_race})"]
        if "health" in attrs:
            parts.append(f"HP {attrs['health']:g}")
        if "magicka" in attrs:
            parts.append(f"MP {attrs['magicka']:g}")
        if "stamina" in attrs:
            parts.append(f"SP {attrs['stamina']:g}")
        if "carryweight" in attrs:
            parts.append(f"CW {attrs['carryweight']:g}")
        if snap.dragon_souls_collected is not None:
            parts.append(f"Souls Collected {snap.dragon_souls_collected}")
        if snap.gold_found is not None:
            parts.append(f"Gold Found {snap.gold_found:,}")
        parts.append(f"Saved {snap.modified_time}")
        self.lbl_save_snapshot.setText("  •  ".join(parts))
        self.lbl_save_snapshot.setStyleSheet(f"color: {PALETTE['gold_bright']};")

    def append_log(self, text: str) -> None:
        self.diag_log.append(text)
