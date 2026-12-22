"""Armour and Shields page with dynamic set-based selection built strictly from indexed ARMO records."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import AddItemCommand, EquipItemCommand
from database.models import RecordRow
from services.item_search import ItemSearchService
from ui.item_browser import ItemBrowserWidget
from ui.theme import PALETTE


class ArmourPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(self, search_service: ItemSearchService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.search_service = search_service
        self._sets_cache: dict[str, list[RecordRow]] = {}
        self._piece_checks: list[tuple[QCheckBox, RecordRow]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        t = QLabel("Armour & Shields")
        t.setObjectName("PageTitle")
        s = QLabel("Armour pieces, shields, circlets, rings, and necklaces discovered from ARMO records.")
        s.setObjectName("PageSubtitle")
        lay.addWidget(t)
        lay.addWidget(s)

        self.tabs = QTabWidget()

        # Tab 1: Reusable browser
        self.browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["ARMO"],
            category_options=[
                ("Helmets", "helmet"),
                ("Cuirasses", "cuirass"),
                ("Gauntlets", "gauntlets"),
                ("Boots", "boots"),
                ("Shields", "shield"),
                ("Circlets", "circlet"),
                ("Rings", "ring"),
                ("Necklaces", "necklace"),
            ],
            show_quantity=True,
            show_armor=True,
            extra_action_builder=self._add_equip_btn,
        )
        self.browser.queue_requested.connect(lambda items: self._dispatch(items, execute=False))
        self.browser.execute_requested.connect(lambda items: self._dispatch(items, execute=True))
        self.tabs.addTab(self.browser, "Browse All Armour")

        # Tab 2: Dynamic Set Selector
        sets_tab = QWidget()
        slay = QVBoxLayout(sets_tab)
        slay.setContentsMargins(10, 10, 10, 10)
        self.set_filter = QLineEdit()
        self.set_filter.setPlaceholderText("Filter discovered armour sets...")
        self.set_filter.textChanged.connect(self._populate_set_list)
        slay.addWidget(self.set_filter)

        splitter = QSplitter()
        self.set_list = QListWidget()
        self.set_list.currentItemChanged.connect(self._on_set_selected)
        splitter.addWidget(self.set_list)

        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(10, 4, 10, 4)
        self.set_title = QLabel("Select an armour set")
        self.set_title.setStyleSheet(f"color: {PALETTE['gold_bright']}; font-size: 15px; font-weight: 600;")
        rlay.addWidget(self.set_title)

        self.pieces_container = QVBoxLayout()
        rlay.addLayout(self.pieces_container)
        rlay.addStretch(1)

        btn_row = QHBoxLayout()
        btn_all = QPushButton("Select All")
        btn_all.clicked.connect(lambda: self._set_all_checks(True))
        btn_row.addWidget(btn_all)

        btn_none = QPushButton("Select None")
        btn_none.clicked.connect(lambda: self._set_all_checks(False))
        btn_row.addWidget(btn_none)

        btn_row.addStretch(1)
        btn_q = QPushButton("Queue Selected Equipment")
        btn_q.clicked.connect(lambda: self._dispatch_set(execute=False))
        btn_row.addWidget(btn_q)

        btn_add = QPushButton("Add Selected Equipment")
        btn_add.setObjectName("PrimaryButton")
        btn_add.clicked.connect(lambda: self._dispatch_set(execute=True))
        btn_row.addWidget(btn_add)
        rlay.addLayout(btn_row)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        slay.addWidget(splitter, stretch=1)
        self.tabs.addTab(sets_tab, "Discovered Armour Sets")

        lay.addWidget(self.tabs, stretch=1)

    def _add_equip_btn(self, bar_layout) -> None:
        btn = QPushButton("Equip Selected")
        btn.clicked.connect(self._equip_selected)
        bar_layout.addWidget(btn)

    def _equip_selected(self) -> None:
        cmds = [
            EquipItemCommand(form_id=r.resolved_form_id, item_name=r.display_name, category="armour")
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
                category="armour",
                expected_record_type=r.record_type,
            )
            for r, qty in items
        ]
        (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def _populate_set_list(self) -> None:
        needle = self.set_filter.text().strip().lower()
        self.set_list.clear()
        for name, pieces in self._sets_cache.items():
            if needle and needle not in name.lower():
                continue
            item = QListWidgetItem(f"{name} ({len(pieces)} discovered pieces)")
            item.setData(256, name)
            self.set_list.addItem(item)

    def _on_set_selected(self, current: QListWidgetItem | None, _prev) -> None:
        while self.pieces_container.count():
            child = self.pieces_container.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._piece_checks.clear()

        if current is None:
            self.set_title.setText("Select an armour set")
            return
        name = current.data(256)
        pieces = self._sets_cache.get(name, [])
        self.set_title.setText(f"{name} — Discovered Pieces Only")
        for piece in pieces:
            label = (
                f"[{piece.category.title()}] {piece.display_name}  "
                f"({piece.resolved_form_id} | {piece.source_plugin}"
                + (f" | AR {piece.armor_rating:g}" if piece.armor_rating is not None else "")
                + ")"
            )
            cb = QCheckBox(label)
            cb.setChecked(True)
            self.pieces_container.addWidget(cb)
            self._piece_checks.append((cb, piece))

    def _set_all_checks(self, state: bool) -> None:
        for cb, _ in self._piece_checks:
            cb.setChecked(state)

    def _dispatch_set(self, execute: bool) -> None:
        cmds = [
            AddItemCommand(
                form_id=rec.resolved_form_id,
                quantity=1,
                item_name=rec.display_name,
                category="armour",
                expected_record_type=rec.record_type,
            )
            for cb, rec in self._piece_checks
            if cb.isChecked()
        ]
        if cmds:
            (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def reload(self) -> None:
        self.browser.reload_plugin_filter()
        self.browser.refresh()
        self._sets_cache = self.search_service.get_armour_sets()
        self._populate_set_list()
