"""Character attributes panel with configurable defaults and reusable presets."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import (
    CHARACTER_ATTRIBUTES,
    ModActorValueCommand,
    SetActorValueCommand,
    SetLevelCommand,
)
from core.config import AppConfig
from services.preset_service import PresetService


class CharacterPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(
        self,
        config: AppConfig,
        preset_service: PresetService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.preset_service = preset_service
        self.attr_inputs: dict[str, tuple[QDoubleSpinBox, QDoubleSpinBox]] = {}
        self._presets: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        t = QLabel("Character")
        t.setObjectName("PageTitle")
        s = QLabel("Modify core attributes via player.setav / player.modav, reset to configured defaults, or apply saved presets.")
        s.setObjectName("PageSubtitle")
        root.addWidget(t)
        root.addWidget(s)

        # Level box
        lvl_box = QGroupBox("Character Level")
        llay = QHBoxLayout(lvl_box)
        llay.addWidget(QLabel("Target Level:"))
        self.level_spin = QSpinBox()
        self.level_spin.setRange(1, 1000)
        self.level_spin.setValue(1)
        llay.addWidget(self.level_spin)
        btn_set_lvl = QPushButton("Set Level")
        btn_set_lvl.setObjectName("PrimaryButton")
        btn_set_lvl.clicked.connect(
            lambda: self.commands_execute.emit(
                [SetLevelCommand(level=self.level_spin.value(), item_name=f"Level {self.level_spin.value()}")]
            )
        )
        llay.addWidget(btn_set_lvl)
        self.save_status_lbl = QLabel("Save snapshot: press F5 in Skyrim to load current stats")
        self.save_status_lbl.setStyleSheet("color: #9aa1ae; font-size: 12px;")
        llay.addSpacing(12)
        llay.addWidget(self.save_status_lbl)
        llay.addStretch(1)
        root.addWidget(lvl_box)

        # Attributes grid
        attr_box = QGroupBox("Core Attributes")
        grid = QGridLayout(attr_box)
        grid.setSpacing(8)
        grid.addWidget(QLabel("Attribute"), 0, 0)
        grid.addWidget(QLabel("Current (from Save)"), 0, 1)
        grid.addWidget(QLabel("Target Value"), 0, 2)
        grid.addWidget(QLabel("Actions"), 0, 3)

        for row_i, (av_key, label, min_v, max_v) in enumerate(CHARACTER_ATTRIBUTES, start=1):
            default_val = float(self.config.actor_value_resets.get(av_key, 100.0))
            grid.addWidget(QLabel(label), row_i, 0)

            cur_spin = QDoubleSpinBox()
            cur_spin.setRange(min_v, max_v)
            cur_spin.setValue(default_val)
            cur_spin.setDecimals(0)
            grid.addWidget(cur_spin, row_i, 1)

            tgt_spin = QDoubleSpinBox()
            tgt_spin.setRange(min_v, max_v)
            tgt_spin.setValue(default_val)
            tgt_spin.setDecimals(0)
            grid.addWidget(tgt_spin, row_i, 2)

            btns = QHBoxLayout()
            b_set = QPushButton("Set")
            b_set.setObjectName("PrimaryButton")
            b_set.clicked.connect(lambda _=False, k=av_key, sp=tgt_spin, lbl=label: self._set_av(k, sp.value(), lbl))
            btns.addWidget(b_set)

            b_inc = QPushButton("+50")
            b_inc.clicked.connect(lambda _=False, k=av_key, lbl=label: self._mod_av(k, 50.0, lbl))
            btns.addWidget(b_inc)

            b_dec = QPushButton("-50")
            b_dec.clicked.connect(lambda _=False, k=av_key, lbl=label: self._mod_av(k, -50.0, lbl))
            btns.addWidget(b_dec)

            b_rst = QPushButton("Reset")
            b_rst.clicked.connect(lambda _=False, k=av_key, lbl=label: self._reset_av(k, lbl))
            btns.addWidget(b_rst)

            b_q = QPushButton("Queue")
            b_q.clicked.connect(
                lambda _=False, k=av_key, sp=tgt_spin, lbl=label: self.commands_queue.emit(
                    [SetActorValueCommand(actor_value=k, value=sp.value(), item_name=lbl, category="character")]
                )
            )
            btns.addWidget(b_q)
            grid.addLayout(btns, row_i, 3)
            self.attr_inputs[av_key] = (cur_spin, tgt_spin)

        root.addWidget(attr_box)

        # Presets panel
        preset_box = QGroupBox("Character Presets")
        play = QHBoxLayout(preset_box)
        self.preset_list = QListWidget()
        play.addWidget(self.preset_list, stretch=2)

        pbtns = QVBoxLayout()
        b_save = QPushButton("Save Current as Preset")
        b_save.clicked.connect(self._save_preset)
        pbtns.addWidget(b_save)

        b_apply = QPushButton("Apply Preset (Queue)")
        b_apply.setObjectName("PrimaryButton")
        b_apply.clicked.connect(lambda: self._apply_preset(execute=False))
        pbtns.addWidget(b_apply)

        b_exec = QPushButton("Apply Preset Now")
        b_exec.clicked.connect(lambda: self._apply_preset(execute=True))
        pbtns.addWidget(b_exec)

        b_exp = QPushButton("Export Preset JSON")
        b_exp.clicked.connect(self._export_preset)
        pbtns.addWidget(b_exp)

        b_imp = QPushButton("Import Preset JSON")
        b_imp.clicked.connect(self._import_preset)
        pbtns.addWidget(b_imp)

        b_del = QPushButton("Delete Preset")
        b_del.setObjectName("DangerButton")
        b_del.clicked.connect(self._delete_preset)
        pbtns.addWidget(b_del)
        pbtns.addStretch(1)
        play.addLayout(pbtns, stretch=1)
        root.addWidget(preset_box, stretch=1)

        self.reload()

    def _set_av(self, key: str, value: float, label: str) -> None:
        self.commands_execute.emit(
            [SetActorValueCommand(actor_value=key, value=value, item_name=label, category="character")]
        )

    def _mod_av(self, key: str, delta: float, label: str) -> None:
        self.commands_execute.emit(
            [ModActorValueCommand(actor_value=key, delta=delta, item_name=label, category="character")]
        )

    def _reset_av(self, key: str, label: str) -> None:
        default_val = float(self.config.actor_value_resets.get(key, 100.0))
        self.attr_inputs[key][1].setValue(default_val)
        self._set_av(key, default_val, f"{label} Reset")

    def apply_save_snapshot(self, snap) -> None:
        if snap is None:
            return
        self.level_spin.setValue(max(1, int(snap.player_level)))
        self.save_status_lbl.setText(
            f"From save: {snap.player_name} • Lvl {snap.player_level} • {snap.modified_time} (press F5 to refresh)"
        )
        self.save_status_lbl.setStyleSheet("color: #e2c588; font-size: 12px;")
        for av_key, val in snap.attributes.items():
            if av_key in self.attr_inputs:
                cur_spin, _tgt_spin = self.attr_inputs[av_key]
                cur_spin.setValue(float(val))

    def reload(self) -> None:
        self._presets = self.preset_service.list_presets()
        self.preset_list.clear()
        for p in self._presets:
            desc = f" — {p['description']}" if p.get("description") else ""
            self.preset_list.addItem(f"{p['name']}{desc}")

    def _save_preset(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Preset", "Preset name:")
        if not ok or not name.strip():
            return
        desc, _ = QInputDialog.getText(self, "Preset Description", "Optional description:")
        attrs = {k: sp[1].value() for k, sp in self.attr_inputs.items()}
        self.preset_service.save_preset(name=name.strip(), attributes=attrs, skills={}, description=desc, level=self.level_spin.value())
        self.reload()

    def _selected_preset(self) -> dict | None:
        idx = self.preset_list.currentRow()
        if 0 <= idx < len(self._presets):
            return self._presets[idx]
        return None

    def _apply_preset(self, execute: bool) -> None:
        preset = self._selected_preset()
        if not preset:
            return
        cmds = self.preset_service.build_commands(preset)
        if cmds:
            (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def _export_preset(self) -> None:
        preset = self._selected_preset()
        if not preset:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Preset", f"{preset['name']}.json", "JSON Files (*.json)")
        if path:
            self.preset_service.export_preset(preset, Path(path))

    def _import_preset(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Preset", "", "JSON Files (*.json)")
        if path:
            try:
                self.preset_service.import_preset(Path(path))
                self.reload()
            except Exception as exc:
                QMessageBox.warning(self, "Import Failed", str(exc))

    def _delete_preset(self) -> None:
        preset = self._selected_preset()
        if preset:
            self.preset_service.delete_preset(preset["name"])
            self.reload()
