"""Weapons and Bows/Ammunition pages backed by the shared ItemBrowserWidget."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from commands.command_models import AddItemCommand, EquipItemCommand
from database.models import RecordRow
from services.item_search import ItemSearchService
from ui.item_browser import ItemBrowserWidget


class WeaponsPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(self, search_service: ItemSearchService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        t = QLabel("Weapons")
        t.setObjectName("PageTitle")
        s = QLabel("Melee weapons and staves discovered dynamically from active plugin WEAP records.")
        s.setObjectName("PageSubtitle")
        lay.addWidget(t)
        lay.addWidget(s)

        self.browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["WEAP"],
            category_options=[
                ("Swords", "sword"),
                ("Greatswords", "greatsword"),
                ("Daggers", "dagger"),
                ("War Axes", "war_axe"),
                ("Battleaxes", "battleaxe"),
                ("Maces", "mace"),
                ("Warhammers", "warhammer"),
                ("Staffs", "staff"),
                ("Bows", "bow"),
                ("Crossbows", "crossbow"),
            ],
            show_quantity=True,
            show_damage=True,
            extra_action_builder=self._add_equip_btn,
        )
        self.browser.queue_requested.connect(lambda items: self._dispatch(items, execute=False))
        self.browser.execute_requested.connect(lambda items: self._dispatch(items, execute=True))
        lay.addWidget(self.browser, stretch=1)

    def _add_equip_btn(self, bar_layout) -> None:
        btn = QPushButton("Equip Selected")
        btn.clicked.connect(self._equip_selected)
        bar_layout.addWidget(btn)

    def _equip_selected(self) -> None:
        cmds = [
            EquipItemCommand(form_id=r.resolved_form_id, item_name=r.display_name, category="weapons")
            for r in self.browser.get_selected_rows()
        ]
        if cmds:
            self.commands_execute.emit(cmds)

    def _dispatch(self, items: list[tuple[RecordRow, int]], execute: bool) -> None:
        cmds = [
            AddItemCommand(
                form_id=r.resolved_form_id,
                quantity=qty,
                item_name=r.display_name,
                category="weapons",
                expected_record_type=r.record_type,
            )
            for r, qty in items
        ]
        (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def reload(self) -> None:
        self.browser.reload_plugin_filter()
        self.browser.refresh()


class BowsAmmoPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(self, search_service: ItemSearchService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        t = QLabel("Bows & Ammunition")
        t.setObjectName("PageTitle")
        s = QLabel("Bows, crossbows, arrows, and bolts indexed from WEAP and AMMO records.")
        s.setObjectName("PageSubtitle")
        lay.addWidget(t)
        lay.addWidget(s)

        self.browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["AMMO", "WEAP"],
            category_options=[
                ("Bows", "bow"),
                ("Crossbows", "crossbow"),
                ("Arrows", "arrow"),
                ("Bolts", "bolt"),
            ],
            show_quantity=True,
            show_damage=True,
        )
        self.browser.queue_requested.connect(lambda items: self._dispatch(items, execute=False))
        self.browser.execute_requested.connect(lambda items: self._dispatch(items, execute=True))
        lay.addWidget(self.browser, stretch=1)

    def _dispatch(self, items: list[tuple[RecordRow, int]], execute: bool) -> None:
        cmds = [
            AddItemCommand(
                form_id=r.resolved_form_id,
                quantity=qty,
                item_name=r.display_name,
                category="bows_ammo",
                expected_record_type=r.record_type,
            )
            for r, qty in items
        ]
        (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def reload(self) -> None:
        self.browser.reload_plugin_filter()
        self.browser.refresh()
