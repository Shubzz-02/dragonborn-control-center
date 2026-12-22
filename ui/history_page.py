"""Automation history and favourite commands page."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import RawConsoleCommand
from services.history_service import HistoryService
from ui.theme import PALETTE


class HistoryPage(QWidget):
    repeat_command_requested = Signal(object)  # RawConsoleCommand

    def __init__(self, history_service: HistoryService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.history_service = history_service
        self._rows: list[dict] = []
        self._favs: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        t = QLabel("Automation History")
        t.setObjectName("PageTitle")
        s = QLabel(
            "Commands sent without SKSE/DLL readback are honestly recorded as Unconfirmed."
        )
        s.setObjectName("PageSubtitle")
        root.addWidget(t)
        root.addWidget(s)

        tabs = QTabWidget()

        # Tab 1: History
        hist_tab = QWidget()
        hlay = QVBoxLayout(hist_tab)
        hlay.setContentsMargins(10, 10, 10, 10)
        bar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search command, item, category, FormID...")
        self.search_input.textChanged.connect(self.reload)
        bar.addWidget(self.search_input, stretch=2)

        self.status_combo = QComboBox()
        self.status_combo.addItems(["All", "Unconfirmed", "Validated", "Sent", "Failed", "Prepared"])
        self.status_combo.currentIndexChanged.connect(self.reload)
        bar.addWidget(self.status_combo)

        b_rep = QPushButton("Repeat Selected")
        b_rep.setObjectName("PrimaryButton")
        b_rep.clicked.connect(self._repeat_selected)
        bar.addWidget(b_rep)

        b_fav = QPushButton("Save as Favourite")
        b_fav.clicked.connect(self._bookmark_selected)
        bar.addWidget(b_fav)

        b_exp = QPushButton("Export...")
        b_exp.clicked.connect(self._export_history)
        bar.addWidget(b_exp)

        b_clr = QPushButton("Clear History")
        b_clr.setObjectName("DangerButton")
        b_clr.clicked.connect(self._clear_history)
        bar.addWidget(b_clr)
        hlay.addLayout(bar)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Timestamp", "Status", "Command", "Category", "Item", "Target Window", "Notes"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 155)
        self.table.setColumnWidth(1, 100)
        self.table.setColumnWidth(2, 260)
        self.table.setColumnWidth(3, 95)
        self.table.setColumnWidth(4, 150)
        self.table.setColumnWidth(5, 160)
        hlay.addWidget(self.table, stretch=1)
        tabs.addTab(hist_tab, "Execution History")

        # Tab 2: Favourite commands
        fav_tab = QWidget()
        flay = QVBoxLayout(fav_tab)
        flay.setContentsMargins(10, 10, 10, 10)
        fbar = QHBoxLayout()
        b_run_fav = QPushButton("Run Selected Favourite")
        b_run_fav.setObjectName("PrimaryButton")
        b_run_fav.clicked.connect(self._run_fav)
        fbar.addWidget(b_run_fav)
        b_del_fav = QPushButton("Delete Favourite")
        b_del_fav.setObjectName("DangerButton")
        b_del_fav.clicked.connect(self._delete_fav)
        fbar.addWidget(b_del_fav)
        fbar.addStretch(1)
        flay.addLayout(fbar)

        self.fav_table = QTableWidget(0, 3)
        self.fav_table.setHorizontalHeaderLabels(["Label", "Command", "Category"])
        self.fav_table.setAlternatingRowColors(True)
        self.fav_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.fav_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.fav_table.verticalHeader().setVisible(False)
        self.fav_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        flay.addWidget(self.fav_table, stretch=1)
        tabs.addTab(fav_tab, "Favourite Commands")

        root.addWidget(tabs, stretch=1)
        self.reload()

    def reload(self) -> None:
        self._rows = self.history_service.search(
            text=self.search_input.text(),
            status=self.status_combo.currentText(),
        )
        self.table.setRowCount(len(self._rows))
        status_colors = {
            "Unconfirmed": PALETTE["warning"],
            "Validated": PALETTE["info"],
            "Sent": PALETTE["success"],
            "Failed": PALETTE["danger"],
            "Prepared": PALETTE["text_muted"],
        }
        for i, r in enumerate(self._rows):
            self.table.setItem(i, 0, QTableWidgetItem(str(r["timestamp"])))
            st_item = QTableWidgetItem(str(r["status"]) + (" (dry)" if r.get("dry_run") else ""))
            st_item.setForeground(QColor(status_colors.get(r["status"], PALETTE["text"])))
            st_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 1, st_item)
            self.table.setItem(i, 2, QTableWidgetItem(str(r["command_text"])))
            self.table.setItem(i, 3, QTableWidgetItem(str(r["category"])))
            self.table.setItem(i, 4, QTableWidgetItem(str(r.get("item_name") or "")))
            self.table.setItem(i, 5, QTableWidgetItem(str(r.get("target_window") or "")))
            self.table.setItem(i, 6, QTableWidgetItem(str(r.get("error_message") or "")))

        self._favs = self.history_service.list_favourite_commands()
        self.fav_table.setRowCount(len(self._favs))
        for i, f in enumerate(self._favs):
            self.fav_table.setItem(i, 0, QTableWidgetItem(str(f["label"])))
            self.fav_table.setItem(i, 1, QTableWidgetItem(str(f["command_text"])))
            self.fav_table.setItem(i, 2, QTableWidgetItem(str(f["category"])))

    def _repeat_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._rows):
            r = self._rows[row]
            self.repeat_command_requested.emit(
                RawConsoleCommand(command_text=r["command_text"], item_name=r.get("item_name", ""), category=r.get("category", "history"))
            )

    def _bookmark_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._rows):
            r = self._rows[row]
            label, ok = QInputDialog.getText(self, "Favourite Command", "Label:", text=r.get("item_name") or r["command_text"])
            if ok and label.strip():
                self.history_service.add_favourite_command(label.strip(), r["command_text"], r.get("category", "general"))
                self.reload()

    def _run_fav(self) -> None:
        row = self.fav_table.currentRow()
        if 0 <= row < len(self._favs):
            f = self._favs[row]
            self.repeat_command_requested.emit(
                RawConsoleCommand(command_text=f["command_text"], item_name=f["label"], category=f["category"])
            )

    def _delete_fav(self) -> None:
        row = self.fav_table.currentRow()
        if 0 <= row < len(self._favs):
            self.history_service.delete_favourite_command(int(self._favs[row]["id"]))
            self.reload()

    def _export_history(self) -> None:
        path, selected = QFileDialog.getSaveFileName(
            self, "Export History", "history.csv", "CSV Files (*.csv);;JSON Files (*.json)"
        )
        if not path:
            return
        out = Path(path)
        if out.suffix.lower() == ".json" or "JSON" in selected:
            cnt = self.history_service.export_json(out)
        else:
            cnt = self.history_service.export_csv(out)
        QMessageBox.information(self, "Export Complete", f"Exported {cnt} history record(s) to:\n{out}")

    def _clear_history(self) -> None:
        if QMessageBox.question(self, "Clear History", "Delete all recorded execution history?") == QMessageBox.StandardButton.Yes:
            self.history_service.clear()
            self.reload()
