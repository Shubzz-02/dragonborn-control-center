"""Dedicated Launch Profiles & Presets page for one-click and auto-run Skyrim setups."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import CHARACTER_ATTRIBUTES, SKILLS
from commands.command_validator import CommandValidator
from core.config import AppConfig, ConfigManager
from services.preset_service import PresetService
from ui.theme import PALETTE


class PresetsPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)
    presets_changed = Signal()

    def __init__(
        self,
        config_manager: ConfigManager,
        preset_service: PresetService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config_manager = config_manager
        self.config: AppConfig = config_manager.config
        self.preset_service = preset_service
        self._presets: list[dict] = []
        self._loading_form = False

        self._toggle_checks: dict[str, QCheckBox] = {}
        self._attr_widgets: dict[str, tuple[QCheckBox, QDoubleSpinBox]] = {}
        self._skill_widgets: dict[str, tuple[QCheckBox, QSpinBox]] = {}

        self._build_ui()
        self.reload()

    def _make_validator(self) -> CommandValidator:
        return CommandValidator(
            max_quantity=self.config.max_quantity,
            allowlisted_commands=self.config.allowlisted_commands,
        )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        t = QLabel("Presets & Launch Profiles")
        t.setObjectName("PageTitle")
        s = QLabel(
            "Bundle toggles (God Mode, Collision, Map Markers), carry weight, stats, skills, and custom "
            "allowlisted console scripts into one-click or auto-run launch profiles."
        )
        s.setObjectName("PageSubtitle")
        s.setWordWrap(True)
        root.addWidget(t)
        root.addWidget(s)

        # Startup profile bar
        startup_box = QGroupBox("Startup Auto-Run Profile")
        slay = QHBoxLayout(startup_box)
        slay.setSpacing(10)
        slay.addWidget(QLabel("Active Startup Profile:"))
        self.startup_combo = QComboBox()
        self.startup_combo.setMinimumWidth(220)
        self.startup_combo.currentIndexChanged.connect(self._on_startup_config_changed)
        slay.addWidget(self.startup_combo)

        self.auto_run_check = QCheckBox("Auto-run when launching app with Skyrim open")
        self.auto_run_check.setChecked(self.config.auto_run_startup_preset)
        self.auto_run_check.toggled.connect(self._on_startup_config_changed)
        slay.addWidget(self.auto_run_check)

        slay.addStretch(1)
        b_run_startup = QPushButton("Run Startup Profile Now")
        b_run_startup.setObjectName("PrimaryButton")
        b_run_startup.clicked.connect(self._run_startup_profile)
        slay.addWidget(b_run_startup)
        root.addWidget(startup_box)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left pane: Profile list + management actions
        left = QWidget()
        llay = QVBoxLayout(left)
        llay.setContentsMargins(0, 0, 8, 0)
        llay.setSpacing(6)

        lbl = QLabel("SAVED PROFILES")
        lbl.setObjectName("StatLabel")
        llay.addWidget(lbl)

        self.preset_list = QListWidget()
        self.preset_list.currentRowChanged.connect(self._on_select_preset)
        llay.addWidget(self.preset_list, stretch=1)

        row1 = QHBoxLayout()
        b_new = QPushButton("New Profile")
        b_new.clicked.connect(self._new_profile)
        row1.addWidget(b_new)

        b_dup = QPushButton("Duplicate")
        b_dup.clicked.connect(self._duplicate_profile)
        row1.addWidget(b_dup)

        b_del = QPushButton("Delete")
        b_del.setObjectName("DangerButton")
        b_del.clicked.connect(self._delete_profile)
        row1.addWidget(b_del)
        llay.addLayout(row1)

        row2 = QHBoxLayout()
        b_set_start = QPushButton("Set as Startup")
        b_set_start.clicked.connect(self._set_selected_as_startup)
        row2.addWidget(b_set_start)

        b_imp = QPushButton("Import")
        b_imp.clicked.connect(self._import_profile)
        row2.addWidget(b_imp)

        b_exp = QPushButton("Export")
        b_exp.clicked.connect(self._export_profile)
        row2.addWidget(b_exp)
        llay.addLayout(row2)

        splitter.addWidget(left)

        # Right pane: scrollable editor + live preview
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(8, 0, 0, 0)
        rlay.setSpacing(8)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        editor_inner = QWidget()
        elay = QVBoxLayout(editor_inner)
        elay.setContentsMargins(4, 4, 8, 4)
        elay.setSpacing(10)

        meta_box = QGroupBox("Profile Details")
        form = QFormLayout(meta_box)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Quality of Life")
        form.addRow("Profile Name:", self.name_input)
        self.desc_input = QLineEdit()
        self.desc_input.setPlaceholderText("Short description of what this profile activates")
        form.addRow("Description:", self.desc_input)
        elay.addWidget(meta_box)

        # Toggles & world options
        tog_box = QGroupBox("Toggles & World Settings")
        tgrid = QGridLayout(tog_box)
        toggle_defs = [
            ("tgm", "God Mode (tgm)"),
            ("tcl", "No Collision (tcl)"),
            ("tfc", "Free Camera (tfc)"),
            ("tm", "Hide HUD (tm)"),
        ]
        for idx, (tkey, label) in enumerate(toggle_defs):
            cb = QCheckBox(label)
            cb.toggled.connect(self._update_preview)
            tgrid.addWidget(cb, idx // 2, idx % 2)
            self._toggle_checks[tkey] = cb

        self.map_markers_check = QCheckBox("Show All Map Markers (tmm 1)")
        self.map_markers_check.toggled.connect(self._update_preview)
        tgrid.addWidget(self.map_markers_check, 2, 0, 1, 2)

        self.level_check = QCheckBox("Set Level:")
        self.level_spin = QSpinBox()
        self.level_spin.setRange(1, 1000)
        self.level_spin.setValue(10)
        self.level_check.toggled.connect(self._update_preview)
        self.level_spin.valueChanged.connect(self._update_preview)
        tgrid.addWidget(self.level_check, 3, 0)
        tgrid.addWidget(self.level_spin, 3, 1)

        self.souls_check = QCheckBox("Add Dragon Souls:")
        self.souls_spin = QSpinBox()
        self.souls_spin.setRange(-100, 500)
        self.souls_spin.setValue(5)
        self.souls_check.toggled.connect(self._update_preview)
        self.souls_spin.valueChanged.connect(self._update_preview)
        tgrid.addWidget(self.souls_check, 4, 0)
        tgrid.addWidget(self.souls_spin, 4, 1)

        self.timescale_check = QCheckBox("Set Timescale:")
        self.timescale_spin = QDoubleSpinBox()
        self.timescale_spin.setRange(0.0, 1000.0)
        self.timescale_spin.setDecimals(1)
        self.timescale_spin.setValue(10.0)
        self.timescale_check.toggled.connect(self._update_preview)
        self.timescale_spin.valueChanged.connect(self._update_preview)
        tgrid.addWidget(self.timescale_check, 5, 0)
        tgrid.addWidget(self.timescale_spin, 5, 1)

        self.hour_check = QCheckBox("Set Game Hour (0–23.9):")
        self.hour_spin = QDoubleSpinBox()
        self.hour_spin.setRange(0.0, 23.9)
        self.hour_spin.setDecimals(1)
        self.hour_spin.setValue(12.0)
        self.hour_check.toggled.connect(self._update_preview)
        self.hour_spin.valueChanged.connect(self._update_preview)
        tgrid.addWidget(self.hour_check, 6, 0)
        tgrid.addWidget(self.hour_spin, 6, 1)
        elay.addWidget(tog_box)

        # Core attributes (storage/carryweight, health, magicka, stamina, speed)
        attr_box = QGroupBox("Core Attributes (check to include)")
        agrid = QGridLayout(attr_box)
        default_vals = {
            "carryweight": 3000.0,
            "health": 500.0,
            "magicka": 500.0,
            "stamina": 500.0,
            "speedmult": 125.0,
        }
        for row_i, (av_key, label, min_v, max_v) in enumerate(CHARACTER_ATTRIBUTES):
            cb = QCheckBox(label)
            sp = QDoubleSpinBox()
            sp.setRange(min_v, max_v)
            sp.setDecimals(0)
            sp.setValue(default_vals.get(av_key, 100.0))
            cb.toggled.connect(self._update_preview)
            sp.valueChanged.connect(self._update_preview)
            agrid.addWidget(cb, row_i, 0)
            agrid.addWidget(sp, row_i, 1)
            self._attr_widgets[av_key] = (cb, sp)
        elay.addWidget(attr_box)

        # Skills (optional)
        skill_box = QGroupBox("Skills (check any skills to include)")
        sk_grid = QGridLayout(skill_box)
        for idx, (skey, slabel) in enumerate(SKILLS):
            cb = QCheckBox(slabel)
            sp = QSpinBox()
            sp.setRange(15, 1000)
            sp.setValue(100)
            cb.toggled.connect(self._update_preview)
            sp.valueChanged.connect(self._update_preview)
            col_pair = (idx % 2) * 2
            row = idx // 2
            sk_grid.addWidget(cb, row, col_pair)
            sk_grid.addWidget(sp, row, col_pair + 1)
            self._skill_widgets[skey] = (cb, sp)
        elay.addWidget(skill_box)

        # Extra allowlisted console lines
        script_box = QGroupBox("Extra Console Script Lines (optional, allowlist-validated)")
        sc_lay = QVBoxLayout(script_box)
        self.script_edit = QPlainTextEdit()
        self.script_edit.setMaximumHeight(110)
        self.script_edit.setPlaceholderText(
            "# One allowlisted Skyrim console command per line\n"
            "# Example:\n"
            "# player.additem <resolved_form_id> 500"
        )
        self.script_edit.textChanged.connect(self._update_preview)
        sc_lay.addWidget(self.script_edit)
        self.script_error_lbl = QLabel("")
        self.script_error_lbl.setStyleSheet(f"color: {PALETTE['danger']}; font-size: 11px;")
        self.script_error_lbl.setWordWrap(True)
        sc_lay.addWidget(self.script_error_lbl)
        elay.addWidget(script_box)

        scroll.setWidget(editor_inner)
        rlay.addWidget(scroll, stretch=3)

        # Live command preview
        prev_lbl = QLabel("PREVIEW — COMMANDS THAT WILL RUN")
        prev_lbl.setObjectName("StatLabel")
        rlay.addWidget(prev_lbl)
        self.preview_edit = QPlainTextEdit()
        self.preview_edit.setReadOnly(True)
        self.preview_edit.setMaximumHeight(110)
        rlay.addWidget(self.preview_edit, stretch=1)

        # Action buttons
        act_row = QHBoxLayout()
        b_save = QPushButton("Save Profile")
        b_save.clicked.connect(self._save_profile)
        act_row.addWidget(b_save)

        act_row.addStretch(1)

        b_queue = QPushButton("Queue Profile")
        b_queue.clicked.connect(lambda: self._dispatch_current(execute=False))
        act_row.addWidget(b_queue)

        b_apply = QPushButton("Apply Profile Now")
        b_apply.setObjectName("PrimaryButton")
        b_apply.clicked.connect(lambda: self._dispatch_current(execute=True))
        act_row.addWidget(b_apply)
        rlay.addLayout(act_row)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        root.addWidget(splitter, stretch=1)

    def reload(self) -> None:
        selected_name = self.name_input.text().strip()
        self._presets = self.preset_service.list_presets()

        self.preset_list.blockSignals(True)
        self.preset_list.clear()
        startup_name = self.config.startup_preset_name.strip().lower()
        restore_idx = 0
        for idx, p in enumerate(self._presets):
            cmds = self.preset_service.build_commands(p, validator=self._make_validator())
            prefix = "★ " if startup_name and p["name"].strip().lower() == startup_name else ""
            item = QListWidgetItem(f"{prefix}{p['name']}  ({len(cmds)} cmds)")
            if p.get("description"):
                item.setToolTip(p["description"])
            self.preset_list.addItem(item)
            if selected_name and p["name"].strip().lower() == selected_name.lower():
                restore_idx = idx
        self.preset_list.blockSignals(False)

        self.startup_combo.blockSignals(True)
        self.startup_combo.clear()
        self.startup_combo.addItem("(None)", "")
        for p in self._presets:
            self.startup_combo.addItem(p["name"], p["name"])
        s_idx = self.startup_combo.findData(self.config.startup_preset_name)
        if s_idx >= 0:
            self.startup_combo.setCurrentIndex(s_idx)
        self.startup_combo.blockSignals(False)

        self.auto_run_check.blockSignals(True)
        self.auto_run_check.setChecked(self.config.auto_run_startup_preset)
        self.auto_run_check.blockSignals(False)

        if self._presets:
            self.preset_list.setCurrentRow(restore_idx)
        else:
            self._clear_form()

    def _clear_form(self) -> None:
        self._loading_form = True
        self.name_input.clear()
        self.desc_input.clear()
        for cb in self._toggle_checks.values():
            cb.setChecked(False)
        self.map_markers_check.setChecked(False)
        self.level_check.setChecked(False)
        self.souls_check.setChecked(False)
        self.timescale_check.setChecked(False)
        self.hour_check.setChecked(False)
        for cb, _ in self._attr_widgets.values():
            cb.setChecked(False)
        for cb, _ in self._skill_widgets.values():
            cb.setChecked(False)
        self.script_edit.clear()
        self._loading_form = False
        self._update_preview()

    def _on_select_preset(self, idx: int) -> None:
        if not (0 <= idx < len(self._presets)):
            return
        preset = self._presets[idx]
        payload = preset.get("payload") or {}

        self._loading_form = True
        self.name_input.setText(str(preset.get("name", "")))
        self.desc_input.setText(str(preset.get("description", "")))

        toggles = {str(t).lower() for t in (payload.get("toggles") or [])}
        for tkey, cb in self._toggle_checks.items():
            cb.setChecked(tkey in toggles)

        self.map_markers_check.setChecked(bool(payload.get("map_markers")))

        if payload.get("level"):
            self.level_check.setChecked(True)
            self.level_spin.setValue(int(payload["level"]))
        else:
            self.level_check.setChecked(False)

        if payload.get("dragon_souls"):
            self.souls_check.setChecked(True)
            self.souls_spin.setValue(int(payload["dragon_souls"]))
        else:
            self.souls_check.setChecked(False)

        if payload.get("timescale") is not None:
            self.timescale_check.setChecked(True)
            self.timescale_spin.setValue(float(payload["timescale"]))
        else:
            self.timescale_check.setChecked(False)

        if payload.get("game_hour") is not None:
            self.hour_check.setChecked(True)
            self.hour_spin.setValue(float(payload["game_hour"]))
        else:
            self.hour_check.setChecked(False)

        attrs = payload.get("attributes") or {}
        for av_key, (cb, sp) in self._attr_widgets.items():
            if av_key in attrs:
                cb.setChecked(True)
                sp.setValue(float(attrs[av_key]))
            else:
                cb.setChecked(False)

        skills = payload.get("skills") or {}
        for skey, (cb, sp) in self._skill_widgets.items():
            if skey in skills:
                cb.setChecked(True)
                sp.setValue(int(skills[skey]))
            else:
                cb.setChecked(False)

        self.script_edit.setPlainText("\n".join(payload.get("script_lines") or []))
        self._loading_form = False
        self._update_preview()

    def _collect_form_preset(self) -> tuple[dict, list[str]]:
        toggles = [k for k, cb in self._toggle_checks.items() if cb.isChecked()]
        attrs = {k: sp.value() for k, (cb, sp) in self._attr_widgets.items() if cb.isChecked()}
        skills = {k: float(sp.value()) for k, (cb, sp) in self._skill_widgets.items() if cb.isChecked()}
        raw_lines = [ln for ln in self.script_edit.toPlainText().splitlines()]
        _, script_errors = self.preset_service.validate_script_lines(raw_lines, validator=self._make_validator())

        payload: dict = {
            "toggles": toggles,
            "attributes": attrs,
            "skills": skills,
            "script_lines": [ln.strip() for ln in raw_lines if ln.strip()],
        }
        if self.map_markers_check.isChecked():
            payload["map_markers"] = True
        if self.level_check.isChecked():
            payload["level"] = int(self.level_spin.value())
        if self.souls_check.isChecked():
            payload["dragon_souls"] = int(self.souls_spin.value())
        if self.timescale_check.isChecked():
            payload["timescale"] = float(self.timescale_spin.value())
        if self.hour_check.isChecked():
            payload["game_hour"] = float(self.hour_spin.value())

        doc = {
            "name": self.name_input.text().strip() or "Untitled Profile",
            "description": self.desc_input.text().strip(),
            "category": "profile",
            "payload": payload,
        }
        return doc, script_errors

    def _update_preview(self) -> None:
        if self._loading_form:
            return
        doc, script_errors = self._collect_form_preset()
        if script_errors:
            self.script_error_lbl.setText(" • ".join(script_errors))
        else:
            self.script_error_lbl.setText("")
        lines = self.preset_service.preview_command_lines(doc, validator=self._make_validator())
        self.preview_edit.setPlainText("\n".join(lines) if lines else "(No actions selected)")

    def _save_profile(self) -> None:
        doc, script_errors = self._collect_form_preset()
        name = doc["name"]
        if not name or name == "Untitled Profile" and not self.name_input.text().strip():
            QMessageBox.warning(self, "Profile Name Required", "Enter a name for this profile before saving.")
            return
        if script_errors:
            QMessageBox.warning(
                self,
                "Invalid Script Lines",
                "Fix the script validation error(s) before saving:\n\n" + "\n".join(script_errors),
            )
            return
        self.preset_service.save_raw_preset(
            name=name,
            payload=doc["payload"],
            description=doc["description"],
            category="profile",
        )
        self.reload()
        self.presets_changed.emit()

    def _dispatch_current(self, execute: bool) -> None:
        doc, script_errors = self._collect_form_preset()
        if script_errors:
            QMessageBox.warning(
                self,
                "Invalid Script Lines",
                "Fix the script validation error(s) before running:\n\n" + "\n".join(script_errors),
            )
            return
        cmds = self.preset_service.build_commands(doc, validator=self._make_validator())
        if not cmds:
            QMessageBox.information(self, "Empty Profile", "Select at least one toggle, stat, skill, or script line.")
            return
        (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def _new_profile(self) -> None:
        self.preset_list.clearSelection()
        self._clear_form()
        self.name_input.setFocus()

    def _duplicate_profile(self) -> None:
        idx = self.preset_list.currentRow()
        if not (0 <= idx < len(self._presets)):
            return
        src = self._presets[idx]["name"]
        new_name, ok = QInputDialog.getText(self, "Duplicate Profile", "New profile name:", text=f"{src} Copy")
        if ok and new_name.strip():
            self.preset_service.duplicate_preset(src, new_name.strip())
            self.name_input.setText(new_name.strip())
            self.reload()
            self.presets_changed.emit()

    def _delete_profile(self) -> None:
        idx = self.preset_list.currentRow()
        if not (0 <= idx < len(self._presets)):
            return
        name = self._presets[idx]["name"]
        if QMessageBox.question(self, "Delete Profile", f"Delete profile '{name}'?") != QMessageBox.StandardButton.Yes:
            return
        self.preset_service.delete_preset(name)
        if self.config.startup_preset_name == name:
            self.config.startup_preset_name = ""
            self.config.auto_run_startup_preset = False
            self.config_manager.save(self.config)
        self.reload()
        self.presets_changed.emit()

    def _set_selected_as_startup(self) -> None:
        idx = self.preset_list.currentRow()
        if not (0 <= idx < len(self._presets)):
            return
        name = self._presets[idx]["name"]
        self.config.startup_preset_name = name
        self.config_manager.save(self.config)
        self.reload()
        QMessageBox.information(
            self,
            "Startup Profile Set",
            f"'{name}' is now your Startup Profile.\n\n"
            "Enable 'Auto-run when launching app with Skyrim open' if you want it applied automatically on launch.",
        )

    def _on_startup_config_changed(self) -> None:
        self.config.startup_preset_name = str(self.startup_combo.currentData() or "")
        self.config.auto_run_startup_preset = self.auto_run_check.isChecked()
        self.config_manager.save(self.config)
        self.reload()

    def _run_startup_profile(self) -> None:
        name = self.config.startup_preset_name.strip()
        if not name:
            QMessageBox.information(self, "No Startup Profile", "Select a Startup Profile first.")
            return
        preset = self.preset_service.get_preset(name)
        if preset is None:
            QMessageBox.warning(self, "Profile Missing", f"Startup profile '{name}' was not found.")
            return
        cmds = self.preset_service.build_commands(preset, validator=self._make_validator())
        if cmds:
            self.commands_execute.emit(cmds)

    def _export_profile(self) -> None:
        doc, _ = self._collect_form_preset()
        path, _ = QFileDialog.getSaveFileName(self, "Export Profile", f"{doc['name']}.json", "JSON Files (*.json)")
        if path:
            self.preset_service.export_preset(doc, Path(path))

    def _import_profile(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Profile", "", "JSON Files (*.json)")
        if path:
            try:
                name = self.preset_service.import_preset(Path(path))
                self.name_input.setText(name)
                self.reload()
                self.presets_changed.emit()
            except Exception as exc:
                QMessageBox.warning(self, "Import Failed", str(exc))
