"""Inventory page covering currency, lockpicks, soul gems, materials, books, scrolls, keys, and misc."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from commands.command_models import AddItemCommand
from database.models import RecordRow
from services.item_search import ItemSearchService
from ui.item_browser import ItemBrowserWidget


class InventoryPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(self, search_service: ItemSearchService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        t = QLabel("Inventory & Supplies")
        t.setObjectName("PageTitle")
        s = QLabel("Gold, lockpicks, soul gems, crafting materials, keys, books, scrolls, and miscellaneous items.")
        s.setObjectName("PageSubtitle")
        lay.addWidget(t)
        lay.addWidget(s)

        self.browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["MISC", "SLGM", "KEYM", "SCRL", "BOOK", "ALCH", "INGR"],
            category_options=[
                ("Currency / Gold", "currency"),
                ("Lockpicks", "lockpick"),
                ("Soul Gems", "soul_gem"),
                ("Crafting Materials", "crafting_material"),
                ("Miscellaneous", "misc"),
                ("Keys", "key"),
                ("Scrolls", "scroll"),
                ("Spell Tomes", "spell_tome"),
                ("Books", "book"),
                ("Potions", "potion"),
                ("Poisons", "poison"),
                ("Food", "food"),
                ("Ingredients", "ingredient"),
            ],
            show_quantity=True,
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
                category="inventory",
                expected_record_type=r.record_type,
            )
            for r, qty in items
        ]
        (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def reload(self) -> None:
        self.browser.reload_plugin_filter()
        self.browser.refresh()
