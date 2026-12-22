"""Shared, data-driven SQLite ItemBrowserWidget reused across all record pages."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from database.models import RecordRow, SearchQuery
from services.item_search import ItemSearchService
from ui.theme import PALETTE


class ItemBrowserWidget(QWidget):
    """Reusable SQLite-backed record browser with multi-select, metadata pane, and actions."""

    queue_requested = Signal(list)   # list[tuple[RecordRow, int]]
    execute_requested = Signal(list) # list[tuple[RecordRow, int]]

    def __init__(
        self,
        search_service: ItemSearchService,
        default_record_types: list[str] | None = None,
        category_options: list[tuple[str, str]] | None = None,
        show_quantity: bool = True,
        show_damage: bool = False,
        show_armor: bool = False,
        show_spell_cost: bool = False,
        show_actor_level: bool = False,
        show_effect_filter: bool = False,
        action_label: str = "Add to Queue",
        apply_label: str = "Apply Selected",
        extra_action_builder: Callable[[QHBoxLayout], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.search_service = search_service
        self.default_record_types = list(default_record_types or [])
        self.category_options = list(category_options or [])
        self.show_quantity = show_quantity
        self.show_damage = show_damage
        self.show_armor = show_armor
        self.show_spell_cost = show_spell_cost
        self.show_actor_level = show_actor_level
        self.show_effect_filter = show_effect_filter
        self.rows: list[RecordRow] = []

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(180)
        self._debounce.timeout.connect(self.refresh)

        self._build_ui(action_label, apply_label, extra_action_builder)

    def _build_ui(
        self,
        action_label: str,
        apply_label: str,
        extra_action_builder: Callable[[QHBoxLayout], None] | None,
    ) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # Filter bar
        bar = QFrame()
        bar.setObjectName("Card")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(10, 8, 10, 8)
        bar_layout.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by name, EditorID, or FormID...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(lambda: self._debounce.start())
        bar_layout.addWidget(self.search_input, stretch=3)

        self.category_combo = QComboBox()
        self.category_combo.addItem("All Categories", "")
        for label, value in self.category_options:
            self.category_combo.addItem(label, value)
        self.category_combo.currentIndexChanged.connect(self.refresh)
        if not self.category_options:
            self.category_combo.setVisible(False)
        bar_layout.addWidget(self.category_combo)

        self.plugin_combo = QComboBox()
        self.plugin_combo.addItem("All Plugins", "")
        self.plugin_combo.setMinimumWidth(140)
        self.plugin_combo.currentIndexChanged.connect(self.refresh)
        bar_layout.addWidget(self.plugin_combo)

        self.effect_input = QLineEdit()
        self.effect_input.setPlaceholderText("Filter by effect...")
        self.effect_input.setClearButtonEnabled(True)
        self.effect_input.setVisible(self.show_effect_filter)
        self.effect_input.textChanged.connect(lambda: self._debounce.start())
        if self.show_effect_filter:
            bar_layout.addWidget(self.effect_input, stretch=1)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Sort: Name (A–Z)", ("display_name", False))
        self.sort_combo.addItem("Sort: Name (Z–A)", ("display_name", True))
        self.sort_combo.addItem("Sort: FormID ↑", ("resolved_form_id", False))
        self.sort_combo.addItem("Sort: FormID ↓", ("resolved_form_id", True))
        self.sort_combo.addItem("Sort: Category (A–Z)", ("category", False))
        self.sort_combo.addItem("Sort: Plugin (A–Z)", ("source_plugin", False))
        if self.show_damage:
            self.sort_combo.addItem("Sort: Base Damage ↓", ("damage", True))
            self.sort_combo.addItem("Sort: Base Damage ↑", ("damage", False))
            self.sort_combo.addItem("Sort: Speed ↓", ("speed", True))
            self.sort_combo.addItem("Sort: Speed ↑", ("speed", False))
            self.sort_combo.addItem("Sort: Reach ↓", ("reach", True))
            self.sort_combo.addItem("Sort: Crit Damage ↓", ("crit_damage", True))
        if self.show_armor:
            self.sort_combo.addItem("Sort: Armour Rating ↓", ("armor_rating", True))
            self.sort_combo.addItem("Sort: Armour Rating ↑", ("armor_rating", False))
        if self.show_spell_cost:
            self.sort_combo.addItem("Sort: Magicka Cost ↑", ("spell_cost", False))
            self.sort_combo.addItem("Sort: Magicka Cost ↓", ("spell_cost", True))
        if self.show_actor_level:
            self.sort_combo.addItem("Sort: Level ↓", ("actor_level", True))
            self.sort_combo.addItem("Sort: Level ↑", ("actor_level", False))
        self.sort_combo.addItem("Sort: Weight ↑", ("weight", False))
        self.sort_combo.addItem("Sort: Weight ↓", ("weight", True))
        self.sort_combo.addItem("Sort: Value ↓", ("value", True))
        self.sort_combo.addItem("Sort: Value ↑", ("value", False))
        self.sort_combo.addItem("Sort: Value / Weight ↓", ("value_weight", True))
        self.sort_combo.currentIndexChanged.connect(self._on_sort_combo_changed)
        bar_layout.addWidget(self.sort_combo)

        self.fav_only_check = QCheckBox("Favourites")
        self.fav_only_check.toggled.connect(self.refresh)
        bar_layout.addWidget(self.fav_only_check)

        root.addWidget(bar)

        # Table + details splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.columns: list[tuple[str, str]] = [
            ("fav", "★"),
            ("name", "Display Name"),
            ("category", "Category"),
            ("fid", "FormID"),
            ("type", "Type"),
        ]
        if self.show_damage:
            self.columns.append(("damage", "Base Dmg"))
            self.columns.append(("speed", "Speed"))
            self.columns.append(("crit", "Crit"))
        if self.show_armor:
            self.columns.append(("armor", "Armour"))
        if self.show_spell_cost:
            self.columns.append(("cost", "Cost"))
        if self.show_actor_level:
            self.columns.append(("level", "Lvl"))
        self.columns.extend([
            ("weight", "Weight"),
            ("value", "Value"),
            ("plugin", "Source Plugin"),
        ])

        self._col_to_sort_key = {
            "name": "display_name",
            "category": "category",
            "fid": "resolved_form_id",
            "type": "record_type",
            "damage": "damage",
            "speed": "speed",
            "crit": "crit_damage",
            "armor": "armor_rating",
            "cost": "spell_cost",
            "level": "actor_level",
            "weight": "weight",
            "value": "value",
            "plugin": "source_plugin",
        }
        self._sort_by = "display_name"
        self._sort_desc = False

        self.table = QTableWidget(0, len(self.columns))
        self.table.setHorizontalHeaderLabels([c[1] for c in self.columns])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(1, Qt.SortOrder.AscendingOrder)
        header.sectionClicked.connect(self._on_header_clicked)
        self.table.setColumnWidth(0, 32)
        self.table.setColumnWidth(1, 240)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(3, 95)
        self.table.setColumnWidth(4, 58)
        self.table.itemSelectionChanged.connect(self._update_details)
        splitter.addWidget(self.table)

        # Details sidebar
        details_frame = QFrame()
        details_frame.setObjectName("Card")
        details_frame.setMinimumWidth(260)
        details_frame.setMaximumWidth(380)
        dlay = QVBoxLayout(details_frame)
        dlay.setContentsMargins(10, 10, 10, 10)
        dlay.setSpacing(6)

        hdr_lbl = QLabel("RECORD DETAILS")
        hdr_lbl.setObjectName("StatLabel")
        dlay.addWidget(hdr_lbl)

        self.detail_text = QTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setPlaceholderText("Select a record to inspect its FormID, plugin, stats, and effects.")
        dlay.addWidget(self.detail_text, stretch=1)

        self.fav_btn = QPushButton("Toggle Favourite")
        self.fav_btn.clicked.connect(self._toggle_favourite)
        dlay.addWidget(self.fav_btn)

        splitter.addWidget(details_frame)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, stretch=1)

        # Action bar
        act_bar = QHBoxLayout()
        act_bar.setSpacing(8)
        self.count_label = QLabel("0 records")
        self.count_label.setObjectName("PageSubtitle")
        act_bar.addWidget(self.count_label)
        act_bar.addStretch(1)

        if self.show_quantity:
            act_bar.addWidget(QLabel("Quantity:"))
            self.qty_spin = QSpinBox()
            self.qty_spin.setRange(1, 100000)
            self.qty_spin.setValue(1)
            self.qty_spin.setMinimumWidth(85)
            act_bar.addWidget(self.qty_spin)
        else:
            self.qty_spin = QSpinBox()
            self.qty_spin.setValue(1)
            self.qty_spin.setVisible(False)

        if extra_action_builder is not None:
            extra_action_builder(act_bar)

        self.queue_btn = QPushButton(action_label)
        self.queue_btn.clicked.connect(self._emit_queue)
        act_bar.addWidget(self.queue_btn)

        self.apply_btn = QPushButton(apply_label)
        self.apply_btn.setObjectName("PrimaryButton")
        self.apply_btn.clicked.connect(self._emit_execute)
        act_bar.addWidget(self.apply_btn)

        root.addLayout(act_bar)

    def reload_plugin_filter(self) -> None:
        current = self.plugin_combo.currentData()
        self.plugin_combo.blockSignals(True)
        self.plugin_combo.clear()
        self.plugin_combo.addItem("All Plugins", "")
        for pname in self.search_service.list_plugins():
            self.plugin_combo.addItem(pname, pname)
        idx = self.plugin_combo.findData(current)
        if idx >= 0:
            self.plugin_combo.setCurrentIndex(idx)
        self.plugin_combo.blockSignals(False)

    def _on_sort_combo_changed(self) -> None:
        sort_by, sort_desc = self.sort_combo.currentData() or ("display_name", False)
        self._sort_by = str(sort_by)
        self._sort_desc = bool(sort_desc)
        self._sync_sort_indicator()
        self.refresh()

    def _on_header_clicked(self, col_index: int) -> None:
        if not (0 <= col_index < len(self.columns)):
            return
        col_key = self.columns[col_index][0]
        sort_key = self._col_to_sort_key.get(col_key)
        if not sort_key:
            return
        if self._sort_by == sort_key:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_by = sort_key
            # Default numeric combat stats to descending (highest first)
            self._sort_desc = sort_key in {"damage", "speed", "reach", "crit_damage", "armor_rating", "value", "actor_level"}
        self._sync_sort_indicator()
        # Keep sort combo synced when matching preset exists
        match_idx = self.sort_combo.findData((self._sort_by, self._sort_desc))
        if match_idx >= 0:
            self.sort_combo.blockSignals(True)
            self.sort_combo.setCurrentIndex(match_idx)
            self.sort_combo.blockSignals(False)
        self.refresh()

    def _sync_sort_indicator(self) -> None:
        header = self.table.horizontalHeader()
        for idx, (col_key, _) in enumerate(self.columns):
            if self._col_to_sort_key.get(col_key) == self._sort_by:
                order = Qt.SortOrder.DescendingOrder if self._sort_desc else Qt.SortOrder.AscendingOrder
                header.setSortIndicator(idx, order)
                header.setSortIndicatorShown(True)
                return
        header.setSortIndicatorShown(False)

    def refresh(self) -> None:
        cat_val = self.category_combo.currentData()
        query = SearchQuery(
            text=self.search_input.text(),
            record_types=self.default_record_types,
            categories=[cat_val] if cat_val else [],
            source_plugin=self.plugin_combo.currentData() or "",
            effect_text=self.effect_input.text() if self.show_effect_filter else "",
            favourites_only=self.fav_only_check.isChecked(),
            sort_by=self._sort_by,
            sort_desc=self._sort_desc,
            limit=300,
            offset=0,
        )
        rows, total = self.search_service.search(query)
        self.rows = rows

        self.table.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            for c_idx, (key, _) in enumerate(self.columns):
                item = QTableWidgetItem()
                if key == "fav":
                    item.setText("★" if row.is_favourite else "")
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    item.setForeground(QColor(PALETTE["gold_bright"]))
                elif key == "name":
                    item.setText(row.display_name)
                elif key == "category":
                    label = row.category.replace("_", " ").title()
                    if row.subcategory:
                        label = f"{label} ({row.subcategory})"
                    item.setText(label)
                elif key == "fid":
                    if row.resolved:
                        item.setText(row.resolved_form_id)
                        item.setForeground(QColor(PALETTE["gold"]))
                    else:
                        item.setText("UNRESOLVED")
                        item.setForeground(QColor(PALETTE["danger"]))
                elif key == "type":
                    item.setText(row.record_type)
                elif key == "damage":
                    item.setText(f"{row.damage:g}" if row.damage is not None else "—")
                elif key == "speed":
                    item.setText(f"{row.speed:g}" if row.speed is not None else "—")
                elif key == "crit":
                    item.setText(str(row.crit_damage) if row.crit_damage is not None else "—")
                elif key == "armor":
                    item.setText(f"{row.armor_rating:g}" if row.armor_rating is not None else "—")
                elif key == "cost":
                    item.setText(str(row.spell_cost) if row.spell_cost is not None else "—")
                elif key == "level":
                    item.setText(str(row.actor_level) if row.actor_level is not None else "—")
                elif key == "weight":
                    item.setText(f"{row.weight:g}" if row.weight is not None else "—")
                elif key == "value":
                    item.setText(str(row.value) if row.value is not None else "—")
                elif key == "plugin":
                    text = row.source_plugin
                    if row.winning_plugin and row.winning_plugin.lower() != row.source_plugin.lower():
                        text = f"{row.source_plugin} (→ {row.winning_plugin})"
                    item.setText(text)
                self.table.setItem(r_idx, c_idx, item)

        shown = len(rows)
        self.count_label.setText(
            f"Showing {shown:,} of {total:,} records" if total > shown else f"{total:,} records"
        )
        self._update_details()

    def get_selected_rows(self) -> list[RecordRow]:
        selected_indices = sorted({idx.row() for idx in self.table.selectionModel().selectedRows()})
        return [self.rows[i] for i in selected_indices if 0 <= i < len(self.rows)]

    def _update_details(self) -> None:
        selected = self.get_selected_rows()
        if not selected:
            self.detail_text.clear()
            return
        if len(selected) > 1:
            names = "\n".join(f"• {r.display_name} ({r.resolved_form_id or 'UNRESOLVED'})" for r in selected[:15])
            extra = f"\n…and {len(selected) - 15} more" if len(selected) > 15 else ""
            self.detail_text.setPlainText(f"{len(selected)} records selected:\n\n{names}{extra}")
            return

        r = selected[0]
        lines = [
            f"Name: {r.display_name}",
            f"EditorID: {r.editor_id or '—'}",
            f"Record Type: {r.record_type}",
            f"Category: {r.category}" + (f" / {r.subcategory}" if r.subcategory else ""),
            f"Resolved FormID: {r.resolved_form_id if r.resolved else 'UNRESOLVED'}",
            f"Original FormID: {r.original_form_id}",
            f"Source Plugin: {r.source_plugin} [{r.plugin_type}]",
            f"Winning Plugin: {r.winning_plugin}",
            f"Load-Order Prefix: {r.load_order_prefix}",
        ]
        if r.resolution_note:
            lines.append(f"Resolution Note: {r.resolution_note}")
        if r.damage is not None:
            lines.append(f"Base Damage: {r.damage:g}")
        if r.speed is not None:
            lines.append(f"Speed: {r.speed:g}")
        if r.reach is not None:
            lines.append(f"Reach: {r.reach:g}")
        if r.crit_damage is not None:
            lines.append(f"Crit Damage: {r.crit_damage}")
        if r.armor_rating is not None:
            lines.append(f"Base Armour Rating: {r.armor_rating:g}")
        if r.weight is not None:
            lines.append(f"Weight: {r.weight:g}")
        if r.value is not None:
            lines.append(f"Base Value: {r.value}")
        if r.spell_cost is not None:
            lines.append(f"Magicka Cost: {r.spell_cost}")
        if r.actor_level is not None:
            lines.append(f"Actor Level: {r.actor_level}")
        if r.effects:
            lines.append("\nEffects (from plugin records):")
            for eff in r.effects:
                lines.append(
                    f"  • {eff['effect_name']} (mag {eff['magnitude']:g}, dur {eff['duration']}s, area {eff['area']})"
                )
        kws = r.metadata.get("keywords")
        if kws:
            lines.append("\nKeywords:")
            lines.append("  " + ", ".join(kws[:15]))
        if r.description:
            lines.append(f"\nDescription:\n{r.description}")
        self.detail_text.setPlainText("\n".join(lines))

    def _toggle_favourite(self) -> None:
        selected = self.get_selected_rows()
        if not selected:
            return
        for row in selected:
            self.search_service.toggle_favourite(row)
        self.refresh()

    def _emit_queue(self) -> None:
        selected = self.get_selected_rows()
        if selected:
            qty = self.qty_spin.value()
            self.queue_requested.emit([(r, qty) for r in selected])

    def _emit_execute(self) -> None:
        selected = self.get_selected_rows()
        if selected:
            qty = self.qty_spin.value()
            self.execute_requested.emit([(r, qty) for r in selected])
