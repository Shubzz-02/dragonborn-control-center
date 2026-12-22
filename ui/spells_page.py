"""Spells, Shouts, Words of Power, and Dragon Souls page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import (
    AddSpellCommand,
    ModDragonSoulsCommand,
    RemoveSpellCommand,
    TeachWordCommand,
    UnlockWordCommand,
)
from database.models import RecordRow
from services.item_search import ItemSearchService
from ui.item_browser import ItemBrowserWidget


class SpellsPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(self, search_service: ItemSearchService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        t = QLabel("Spells & Shouts")
        t.setObjectName("PageTitle")
        s = QLabel("Record-type-aware commands for SPEL, SHOU, and WOOP records discovered in installed plugins.")
        s.setObjectName("PageSubtitle")
        root.addWidget(t)
        root.addWidget(s)

        # Dragon souls quick control
        souls_bar = QHBoxLayout()
        souls_bar.addWidget(QLabel("Dragon Souls adjustment:"))
        self.souls_spin = QSpinBox()
        self.souls_spin.setRange(-100, 100)
        self.souls_spin.setValue(5)
        souls_bar.addWidget(self.souls_spin)
        b_souls = QPushButton("Add / Adjust Dragon Souls")
        b_souls.setObjectName("PrimaryButton")
        b_souls.clicked.connect(
            lambda: self.commands_execute.emit(
                [ModDragonSoulsCommand(delta=self.souls_spin.value(), item_name="Dragon Souls")]
            )
        )
        souls_bar.addWidget(b_souls)
        souls_bar.addStretch(1)
        root.addLayout(souls_bar)

        tabs = QTabWidget()

        self.spell_browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["SPEL"],
            category_options=[
                ("Spells", "spell"),
                ("Powers", "power"),
                ("Lesser Powers", "lesser_power"),
                ("Abilities", "ability"),
                ("Voice", "voice"),
            ],
            show_quantity=False,
            show_spell_cost=True,
            action_label="Queue Add Spell",
            apply_label="Add Selected Spell",
            extra_action_builder=self._add_remove_spell_btn,
        )
        self.spell_browser.queue_requested.connect(lambda items: self._dispatch_spells(items, False, True))
        self.spell_browser.execute_requested.connect(lambda items: self._dispatch_spells(items, True, True))
        tabs.addTab(self.spell_browser, "Spells")

        self.shout_browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["WOOP", "SHOU"],
            category_options=[
                ("Words of Power", "word_of_power"),
                ("Shouts", "shout"),
            ],
            show_quantity=False,
            action_label="Queue Teach Word",
            apply_label="Teach & Unlock Word",
        )
        self.shout_browser.queue_requested.connect(lambda items: self._dispatch_words(items, False))
        self.shout_browser.execute_requested.connect(lambda items: self._dispatch_words(items, True))
        tabs.addTab(self.shout_browser, "Shouts & Words of Power")

        root.addWidget(tabs, stretch=1)

    def _add_remove_spell_btn(self, bar_layout) -> None:
        btn = QPushButton("Remove Selected Spell")
        btn.setObjectName("DangerButton")
        btn.clicked.connect(
            lambda: self._dispatch_spells([(r, 1) for r in self.spell_browser.get_selected_rows()], True, False)
        )
        bar_layout.addWidget(btn)

    def _dispatch_spells(self, items: list[tuple[RecordRow, int]], execute: bool, add: bool) -> None:
        cls = AddSpellCommand if add else RemoveSpellCommand
        cmds = [cls(form_id=r.resolved_form_id, item_name=r.display_name, category="spells") for r, _ in items]
        if cmds:
            (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def _dispatch_words(self, items: list[tuple[RecordRow, int]], execute: bool) -> None:
        cmds = []
        for r, _ in items:
            if r.record_type == "WOOP":
                cmds.append(TeachWordCommand(form_id=r.resolved_form_id, item_name=r.display_name))
                cmds.append(UnlockWordCommand(form_id=r.resolved_form_id, item_name=r.display_name))
            elif r.record_type == "SHOU":
                for w in r.metadata.get("words", []):
                    if w.get("resolved") and w.get("word_form_id"):
                        wfid = w["word_form_id"]
                        cmds.append(TeachWordCommand(form_id=wfid, item_name=f"{r.display_name} word"))
                        cmds.append(UnlockWordCommand(form_id=wfid, item_name=f"{r.display_name} word"))
        if cmds:
            (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def reload(self) -> None:
        self.spell_browser.reload_plugin_filter()
        self.spell_browser.refresh()
        self.shout_browser.reload_plugin_filter()
        self.shout_browser.refresh()
