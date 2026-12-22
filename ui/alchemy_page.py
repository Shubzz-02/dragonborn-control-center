"""Alchemy page with verified effect search and ingredient combination finder."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import AddItemCommand
from database.models import RecordRow
from services.item_search import ItemSearchService
from ui.item_browser import ItemBrowserWidget


class AlchemyPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(self, search_service: ItemSearchService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.search_service = search_service
        self._combos: list[tuple[RecordRow, RecordRow, str]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        t = QLabel("Alchemy")
        t.setObjectName("PageTitle")
        s = QLabel("Ingredients, potions, poisons, and verified ingredient combinations derived from installed MGEF/INGR records.")
        s.setObjectName("PageSubtitle")
        lay.addWidget(t)
        lay.addWidget(s)

        tabs = QTabWidget()

        self.browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["INGR", "ALCH"],
            category_options=[
                ("Ingredients", "ingredient"),
                ("Potions", "potion"),
                ("Poisons", "poison"),
                ("Food", "food"),
            ],
            show_quantity=True,
            show_effect_filter=True,
        )
        self.browser.queue_requested.connect(lambda items: self._dispatch(items, execute=False))
        self.browser.execute_requested.connect(lambda items: self._dispatch(items, execute=True))
        tabs.addTab(self.browser, "Ingredients & Potions")

        # Tab 2: Combinations derived strictly from indexed effects
        combo_tab = QWidget()
        clay = QVBoxLayout(combo_tab)
        clay.setContentsMargins(10, 10, 10, 10)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Verified Effect:"))
        self.effect_combo = QComboBox()
        self.effect_combo.setMinimumWidth(260)
        self.effect_combo.currentIndexChanged.connect(self._find_combos)
        bar.addWidget(self.effect_combo, stretch=1)
        bar.addWidget(QLabel("Qty each:"))
        self.combo_qty = QSpinBox()
        self.combo_qty.setRange(1, 1000)
        self.combo_qty.setValue(5)
        bar.addWidget(self.combo_qty)
        btn_add_pair = QPushButton("Add Selected Pair")
        btn_add_pair.setObjectName("PrimaryButton")
        btn_add_pair.clicked.connect(self._add_selected_pair)
        bar.addWidget(btn_add_pair)
        clay.addLayout(bar)

        self.combo_table = QTableWidget(0, 4)
        self.combo_table.setHorizontalHeaderLabels(["Ingredient A", "Ingredient B", "Shared Effect(s)", "Sources"])
        self.combo_table.setAlternatingRowColors(True)
        self.combo_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.combo_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.combo_table.verticalHeader().setVisible(False)
        self.combo_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        clay.addWidget(self.combo_table, stretch=1)

        tabs.addTab(combo_tab, "Ingredient Combinations")
        lay.addWidget(tabs, stretch=1)

    def _dispatch(self, items: list[tuple[RecordRow, int]], execute: bool) -> None:
        cmds = [
            AddItemCommand(
                form_id=r.resolved_form_id,
                quantity=qty,
                item_name=r.display_name,
                category="alchemy",
                expected_record_type=r.record_type,
            )
            for r, qty in items
        ]
        (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def _find_combos(self) -> None:
        eff = self.effect_combo.currentText()
        if not eff:
            self.combo_table.setRowCount(0)
            self._combos = []
            return
        self._combos = self.search_service.find_ingredient_combos(eff)
        self.combo_table.setRowCount(len(self._combos))
        for i, (a, b, shared) in enumerate(self._combos):
            self.combo_table.setItem(i, 0, QTableWidgetItem(f"{a.display_name} ({a.resolved_form_id})"))
            self.combo_table.setItem(i, 1, QTableWidgetItem(f"{b.display_name} ({b.resolved_form_id})"))
            self.combo_table.setItem(i, 2, QTableWidgetItem(shared))
            self.combo_table.setItem(i, 3, QTableWidgetItem(f"{a.source_plugin} + {b.source_plugin}"))

    def _add_selected_pair(self) -> None:
        row = self.combo_table.currentRow()
        if 0 <= row < len(self._combos):
            a, b, _ = self._combos[row]
            qty = self.combo_qty.value()
            self._dispatch([(a, qty), (b, qty)], execute=True)

    def reload(self) -> None:
        self.browser.reload_plugin_filter()
        self.browser.refresh()
        current = self.effect_combo.currentText()
        self.effect_combo.blockSignals(True)
        self.effect_combo.clear()
        for eff in self.search_service.get_alchemy_effects():
            self.effect_combo.addItem(eff)
        idx = self.effect_combo.findText(current)
        if idx >= 0:
            self.effect_combo.setCurrentIndex(idx)
        self.effect_combo.blockSignals(False)
        self._find_combos()
