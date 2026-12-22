"""Application settings, target window selection, load-order viewer, and index error log."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from commands.windows_controller import WindowInfo, WindowsInputController
from core.config import AppConfig, ConfigManager
from database.repository import DatabaseRepository


class SettingsPage(QWidget):
    settings_saved = Signal()
    mock_mode_toggled = Signal(bool)

    def __init__(
        self,
        config_manager: ConfigManager,
        controller: WindowsInputController,
        repository: DatabaseRepository,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config_manager = config_manager
        self.controller = controller
        self.repository = repository
        self._windows: list[WindowInfo] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        t = QLabel("Settings & Diagnostics")
        t.setObjectName("PageTitle")
        s = QLabel("Configure Skyrim paths, console key layout, automation delays, safety allowlist, and inspect load order.")
        s.setObjectName("PageSubtitle")
        root.addWidget(t)
        root.addWidget(s)

        tabs = QTabWidget()

        # Tab 1: General & Discovery
        gen_scroll = QScrollArea()
        gen_scroll.setWidgetResizable(True)
        gen = QWidget()
        form = QFormLayout(gen)
        form.setContentsMargins(14, 14, 14, 14)
        form.setSpacing(10)

        self.dir_input = QLineEdit()
        dir_row = QHBoxLayout()
        dir_row.addWidget(self.dir_input, stretch=1)
        b_dir = QPushButton("Browse...")
        b_dir.clicked.connect(self._browse_skyrim_dir)
        dir_row.addWidget(b_dir)
        form.addRow("Manual Skyrim Directory:", dir_row)

        self.plugins_txt_input = QLineEdit()
        ptxt_row = QHBoxLayout()
        ptxt_row.addWidget(self.plugins_txt_input, stretch=1)
        b_ptxt = QPushButton("Browse...")
        b_ptxt.clicked.connect(lambda: self._browse_file(self.plugins_txt_input, "plugins.txt"))
        ptxt_row.addWidget(b_ptxt)
        form.addRow("Manual plugins.txt:", ptxt_row)

        self.lo_txt_input = QLineEdit()
        lotxt_row = QHBoxLayout()
        lotxt_row.addWidget(self.lo_txt_input, stretch=1)
        b_lotxt = QPushButton("Browse...")
        b_lotxt.clicked.connect(lambda: self._browse_file(self.lo_txt_input, "loadorder.txt"))
        lotxt_row.addWidget(b_lotxt)
        form.addRow("Manual loadorder.txt:", lotxt_row)

        self.saves_dir_input = QLineEdit()
        sdir_row = QHBoxLayout()
        sdir_row.addWidget(self.saves_dir_input, stretch=1)
        b_sdir = QPushButton("Browse...")
        b_sdir.clicked.connect(self._browse_saves_dir)
        sdir_row.addWidget(b_sdir)
        form.addRow("Manual Saves Folder (.ess):", sdir_row)

        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["English", "French", "German", "Spanish", "Italian", "Polish", "Russian", "Japanese", "Chinese"])
        form.addRow("Strings Language:", self.lang_combo)

        self.mock_check = QCheckBox("Enable Mock / Dev Mode (synthetic binary fixture DB, no Skyrim needed)")
        form.addRow("Development Mode:", self.mock_check)

        # Target window selector
        win_row = QHBoxLayout()
        self.window_combo = QComboBox()
        win_row.addWidget(self.window_combo, stretch=1)
        b_ref_win = QPushButton("Refresh Windows")
        b_ref_win.clicked.connect(self.refresh_windows)
        win_row.addWidget(b_ref_win)
        form.addRow("Target Game Window:", win_row)

        self.console_key_input = QLineEdit()
        form.addRow("Console Key Label:", self.console_key_input)

        self.vk_spin = QSpinBox()
        self.vk_spin.setRange(1, 255)
        self.vk_spin.setDisplayIntegerBase(16)
        self.vk_spin.setPrefix("0x")
        form.addRow("Console Virtual-Key (VK):", self.vk_spin)

        self.use_scan_check = QCheckBox("Send console key via hardware scan code (recommended for non-US layouts)")
        form.addRow("", self.use_scan_check)

        self.scan_spin = QSpinBox()
        self.scan_spin.setRange(1, 255)
        self.scan_spin.setDisplayIntegerBase(16)
        self.scan_spin.setPrefix("0x")
        form.addRow("Console Scan Code:", self.scan_spin)

        self.input_method_combo = QComboBox()
        self.input_method_combo.addItem("Hardware Scan Codes (Recommended for Skyrim SE/AE)", "scancode")
        self.input_method_combo.addItem("Unicode SendInput (key-by-key)", "unicode")
        self.input_method_combo.addItem("Clipboard Paste (requires console paste mod)", "clipboard")
        form.addRow("Command Input Method:", self.input_method_combo)

        self.open_delay_spin = QSpinBox()
        self.open_delay_spin.setRange(20, 2000)
        self.open_delay_spin.setSuffix(" ms")
        form.addRow("Console Open Delay:", self.open_delay_spin)

        self.between_delay_spin = QSpinBox()
        self.between_delay_spin.setRange(20, 5000)
        self.between_delay_spin.setSuffix(" ms")
        form.addRow("Between-Command Delay:", self.between_delay_spin)

        self.max_qty_spin = QSpinBox()
        self.max_qty_spin.setRange(1, 1000000)
        form.addRow("Max Item Quantity:", self.max_qty_spin)

        self.dry_run_check = QCheckBox("Dry-run mode (validate & log commands without sending keystrokes)")
        form.addRow("Safety:", self.dry_run_check)

        self.focus_check = QCheckBox("Require target window foreground focus before sending input")
        form.addRow("", self.focus_check)

        self.confirm_multi_check = QCheckBox("Confirm before executing multi-command queues")
        form.addRow("", self.confirm_multi_check)

        self.close_console_check = QCheckBox("Close Skyrim console automatically after submitting command")
        form.addRow("", self.close_console_check)

        # In-game overlay settings
        from commands.hotkey_manager import OVERLAY_HOTKEY_PRESETS

        self.overlay_enabled_check = QCheckBox("Enable global hotkey overlay (Borderless Windowed / Windowed mode)")
        form.addRow("In-Game Overlay:", self.overlay_enabled_check)

        self.overlay_hotkey_combo = QComboBox()
        for lbl, vk in OVERLAY_HOTKEY_PRESETS:
            self.overlay_hotkey_combo.addItem(lbl, vk)
        form.addRow("Overlay Toggle Hotkey:", self.overlay_hotkey_combo)

        self.overlay_opacity_spin = QSpinBox()
        self.overlay_opacity_spin.setRange(50, 100)
        self.overlay_opacity_spin.setSuffix(" %")
        form.addRow("Overlay Opacity:", self.overlay_opacity_spin)

        self.overlay_autohide_check = QCheckBox("Auto-hide overlay after clicking an action (returns focus to Skyrim)")
        form.addRow("", self.overlay_autohide_check)

        self.allowlist_edit = QPlainTextEdit()
        self.allowlist_edit.setMaximumHeight(110)
        form.addRow("Script Command Allowlist\n(one verb per line):", self.allowlist_edit)

        gen_scroll.setWidget(gen)
        tabs.addTab(gen_scroll, "Configuration")

        # Tab 2: Load Order & Plugins
        self.plugin_table = QTableWidget(0, 6)
        self.plugin_table.setHorizontalHeaderLabels(["Slot", "Plugin", "Type", "Active", "Strings", "Status"])
        self.plugin_table.setAlternatingRowColors(True)
        self.plugin_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.plugin_table.verticalHeader().setVisible(False)
        self.plugin_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        tabs.addTab(self.plugin_table, "Indexed Plugins / Load Order")

        # Tab 3: Index Errors & Warnings
        self.error_table = QTableWidget(0, 4)
        self.error_table.setHorizontalHeaderLabels(["Timestamp", "Plugin", "Severity", "Message"])
        self.error_table.setAlternatingRowColors(True)
        self.error_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.error_table.verticalHeader().setVisible(False)
        self.error_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.error_table.horizontalHeader().setStretchLastSection(True)
        tabs.addTab(self.error_table, "Index Errors & Warnings")

        root.addWidget(tabs, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        b_save = QPushButton("Save Settings")
        b_save.setObjectName("PrimaryButton")
        b_save.clicked.connect(self._save)
        btn_row.addWidget(b_save)
        root.addLayout(btn_row)

        self.load_from_config()
        self.refresh_windows()
        self.reload_diagnostics()

    def load_from_config(self) -> None:
        c: AppConfig = self.config_manager.config
        self.dir_input.setText(c.manual_skyrim_dir)
        self.plugins_txt_input.setText(c.manual_plugins_txt)
        self.lo_txt_input.setText(c.manual_loadorder_txt)
        self.saves_dir_input.setText(c.manual_saves_dir)
        idx = self.lang_combo.findText(c.language)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.mock_check.setChecked(c.mock_mode)
        self.console_key_input.setText(c.console_key)
        self.vk_spin.setValue(c.console_key_vk)
        self.use_scan_check.setChecked(c.use_scan_code)
        self.scan_spin.setValue(c.console_scan_code)
        mi = self.input_method_combo.findData(c.input_method)
        if mi >= 0:
            self.input_method_combo.setCurrentIndex(mi)
        self.open_delay_spin.setValue(c.console_open_delay_ms)
        self.between_delay_spin.setValue(c.between_commands_delay_ms)
        self.max_qty_spin.setValue(c.max_quantity)
        self.dry_run_check.setChecked(c.dry_run)
        self.focus_check.setChecked(c.require_foreground_focus)
        self.confirm_multi_check.setChecked(c.confirm_multi_command)
        self.close_console_check.setChecked(c.console_close_after_send)
        self.overlay_enabled_check.setChecked(c.overlay_enabled)
        hki = self.overlay_hotkey_combo.findData(c.overlay_hotkey_vk)
        if hki >= 0:
            self.overlay_hotkey_combo.setCurrentIndex(hki)
        self.overlay_opacity_spin.setValue(c.overlay_opacity)
        self.overlay_autohide_check.setChecked(c.overlay_auto_hide)
        self.allowlist_edit.setPlainText("\n".join(c.allowlisted_commands))

    def refresh_windows(self) -> None:
        self.window_combo.clear()
        self.window_combo.addItem("Auto-detect running Skyrim window", None)
        self._windows = self.controller.find_all_visible_windows()
        for w in self._windows:
            label = f"{w.title} ({w.process_name}, PID {w.pid})" if w.process_name else f"{w.title} (PID {w.pid})"
            self.window_combo.addItem(label, w)

    def reload_diagnostics(self) -> None:
        plugins = self.repository.get_indexed_plugins()
        self.plugin_table.setRowCount(len(plugins))
        for i, p in enumerate(plugins):
            self.plugin_table.setItem(i, 0, QTableWidgetItem(str(p["load_order_prefix"])))
            self.plugin_table.setItem(i, 1, QTableWidgetItem(str(p["filename"])))
            self.plugin_table.setItem(i, 2, QTableWidgetItem(str(p["plugin_type"])))
            self.plugin_table.setItem(i, 3, QTableWidgetItem("Yes" if p["active"] else "No"))
            self.plugin_table.setItem(i, 4, QTableWidgetItem(str(p["strings_source"] or "—")))
            st = str(p["parse_status"])
            if p["error_message"]:
                st += f": {p['error_message'][:50]}"
            self.plugin_table.setItem(i, 5, QTableWidgetItem(st))

        errs = self.repository.get_index_errors()
        self.error_table.setRowCount(len(errs))
        for i, e in enumerate(errs):
            self.error_table.setItem(i, 0, QTableWidgetItem(str(e["timestamp"])))
            self.error_table.setItem(i, 1, QTableWidgetItem(str(e["plugin_name"])))
            self.error_table.setItem(i, 2, QTableWidgetItem(str(e["severity"])))
            self.error_table.setItem(i, 3, QTableWidgetItem(str(e["message"])))

    def _browse_skyrim_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Skyrim Special/Anniversary Edition Directory")
        if path:
            self.dir_input.setText(path)

    def _browse_saves_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Skyrim Saves Folder")
        if path:
            self.saves_dir_input.setText(path)

    def _browse_file(self, target: QLineEdit, title: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, f"Select {title}", "", "Text Files (*.txt);;All Files (*.*)")
        if path:
            target.setText(path)

    def _save(self) -> None:
        c = self.config_manager.config
        prev_mock = c.mock_mode

        c.manual_skyrim_dir = self.dir_input.text().strip()
        c.manual_plugins_txt = self.plugins_txt_input.text().strip()
        c.manual_loadorder_txt = self.lo_txt_input.text().strip()
        c.manual_saves_dir = self.saves_dir_input.text().strip()
        c.language = self.lang_combo.currentText()
        c.mock_mode = self.mock_check.isChecked()
        c.console_key = self.console_key_input.text().strip() or "`"
        c.console_key_vk = self.vk_spin.value()
        c.use_scan_code = self.use_scan_check.isChecked()
        c.console_scan_code = self.scan_spin.value()
        c.input_method = self.input_method_combo.currentData() or "clipboard"
        c.console_open_delay_ms = self.open_delay_spin.value()
        c.between_commands_delay_ms = self.between_delay_spin.value()
        c.max_quantity = self.max_qty_spin.value()
        c.dry_run = self.dry_run_check.isChecked()
        c.require_foreground_focus = self.focus_check.isChecked()
        c.confirm_multi_command = self.confirm_multi_check.isChecked()
        c.console_close_after_send = self.close_console_check.isChecked()
        c.overlay_enabled = self.overlay_enabled_check.isChecked()
        c.overlay_hotkey_vk = int(self.overlay_hotkey_combo.currentData() or 0x77)
        c.overlay_hotkey_label = self.overlay_hotkey_combo.currentText()
        c.overlay_opacity = self.overlay_opacity_spin.value()
        c.overlay_auto_hide = self.overlay_autohide_check.isChecked()
        c.allowlisted_commands = [
            line.strip().lower() for line in self.allowlist_edit.toPlainText().splitlines() if line.strip()
        ]
        self.config_manager.save(c)

        selected_win = self.window_combo.currentData()
        self.controller.set_target_window(selected_win)

        if prev_mock != c.mock_mode:
            self.mock_mode_toggled.emit(c.mock_mode)
        self.settings_saved.emit()
        QMessageBox.information(self, "Settings Saved", "Configuration saved successfully.")
