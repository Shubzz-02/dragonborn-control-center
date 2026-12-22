"""Skills (18 Skyrim skills) and dynamic Perk browser page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import (
    SKILLS,
    AddPerkCommand,
    ModActorValueCommand,
    RemovePerkCommand,
    SetActorValueCommand,
)
from core.config import AppConfig
from database.models import RecordRow
from services.item_search import ItemSearchService
from ui.item_browser import ItemBrowserWidget


class SkillsPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(
        self,
        config: AppConfig,
        search_service: ItemSearchService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.skill_spins: dict[str, QSpinBox] = {}
        self.skill_current_labels: dict[str, QLabel] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        t = QLabel("Skills & Perks")
        t.setObjectName("PageTitle")
        s = QLabel("Adjust all 18 skills or add/remove dynamically discovered PERK records. Setting a skill to 100 never auto-grants perks.")
        s.setObjectName("PageSubtitle")
        root.addWidget(t)
        root.addWidget(s)

        tabs = QTabWidget()

        # Tab 1: Skills
        skills_container = QWidget()
        sc_lay = QVBoxLayout(skills_container)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setSpacing(8)
        grid.addWidget(QLabel("Skill"), 0, 0)
        grid.addWidget(QLabel("Current (Save)"), 0, 1)
        grid.addWidget(QLabel("Target"), 0, 2)
        grid.addWidget(QLabel("Actions"), 0, 3)

        for row_i, (key, label) in enumerate(SKILLS, start=1):
            grid.addWidget(QLabel(label), row_i, 0)
            cur_lbl = QLabel("—")
            cur_lbl.setStyleSheet("color: #e2c588; font-weight: 600;")
            grid.addWidget(cur_lbl, row_i, 1)
            self.skill_current_labels[key] = cur_lbl

            spin = QSpinBox()
            spin.setRange(15, 1000)
            spin.setValue(int(self.config.skill_reset_value))
            grid.addWidget(spin, row_i, 2)
            self.skill_spins[key] = spin

            btns = QHBoxLayout()
            b_set = QPushButton("Set")
            b_set.setObjectName("PrimaryButton")
            b_set.clicked.connect(lambda _=False, k=key, sp=spin, lbl=label: self._set_skill(k, sp.value(), lbl))
            btns.addWidget(b_set)

            b_plus = QPushButton("+10")
            b_plus.clicked.connect(lambda _=False, k=key, lbl=label: self._mod_skill(k, 10, lbl))
            btns.addWidget(b_plus)

            b_max = QPushButton("100")
            b_max.clicked.connect(lambda _=False, k=key, sp=spin, lbl=label: self._set_and_spin(k, sp, 100, lbl))
            btns.addWidget(b_max)

            b_rst = QPushButton("Reset")
            b_rst.clicked.connect(
                lambda _=False, k=key, sp=spin, lbl=label: self._set_and_spin(k, sp, int(self.config.skill_reset_value), lbl)
            )
            btns.addWidget(b_rst)

            b_q = QPushButton("Queue")
            b_q.clicked.connect(
                lambda _=False, k=key, sp=spin, lbl=label: self.commands_queue.emit(
                    [SetActorValueCommand(actor_value=k, value=float(sp.value()), item_name=lbl, category="skills")]
                )
            )
            btns.addWidget(b_q)
            grid.addLayout(btns, row_i, 3)

        scroll.setWidget(inner)
        sc_lay.addWidget(scroll, stretch=1)
        tabs.addTab(skills_container, "Skills (18)")

        # Tab 2: Dynamic Perks
        self.perk_browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["PERK"],
            show_quantity=False,
            action_label="Queue Add Perk",
            apply_label="Add Selected Perk",
            extra_action_builder=self._add_remove_perk_btn,
        )
        self.perk_browser.queue_requested.connect(lambda items: self._dispatch_perks(items, execute=False, add=True))
        self.perk_browser.execute_requested.connect(lambda items: self._dispatch_perks(items, execute=True, add=True))
        tabs.addTab(self.perk_browser, "Discovered Perks")

        root.addWidget(tabs, stretch=1)

    def _add_remove_perk_btn(self, bar_layout) -> None:
        btn = QPushButton("Remove Selected Perk")
        btn.setObjectName("DangerButton")
        btn.clicked.connect(
            lambda: self._dispatch_perks(
                [(r, 1) for r in self.perk_browser.get_selected_rows()], execute=True, add=False
            )
        )
        bar_layout.addWidget(btn)

    def _set_skill(self, key: str, value: int, label: str) -> None:
        self.commands_execute.emit(
            [SetActorValueCommand(actor_value=key, value=float(value), item_name=label, category="skills")]
        )

    def _mod_skill(self, key: str, delta: int, label: str) -> None:
        self.commands_execute.emit(
            [ModActorValueCommand(actor_value=key, delta=float(delta), item_name=label, category="skills")]
        )

    def _set_and_spin(self, key: str, spin: QSpinBox, value: int, label: str) -> None:
        spin.setValue(value)
        self._set_skill(key, value, label)

    def _dispatch_perks(self, items: list[tuple[RecordRow, int]], execute: bool, add: bool) -> None:
        cls = AddPerkCommand if add else RemovePerkCommand
        cmds = [cls(form_id=r.resolved_form_id, item_name=r.display_name, category="perks") for r, _ in items]
        if cmds:
            (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def apply_save_snapshot(self, snap) -> None:
        if snap is None:
            return
        for key, lbl in self.skill_current_labels.items():
            val = snap.skills.get(key)
            lbl.setText(f"{val:g}" if val is not None else "—")

    def reload(self) -> None:
        self.perk_browser.reload_plugin_filter()
        self.perk_browser.refresh()
