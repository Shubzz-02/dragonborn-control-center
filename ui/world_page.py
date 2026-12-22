"""World, teleportation (cells), weather, timescale, and utility toggles page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import (
    CenterOnCellCommand,
    ForceWeatherCommand,
    MapMarkersCommand,
    SetGameHourCommand,
    SetGlobalCommand,
    ToggleCommand,
)
from database.models import RecordRow
from services.item_search import ItemSearchService
from ui.item_browser import ItemBrowserWidget


class WorldPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(self, search_service: ItemSearchService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        t = QLabel("World & Teleportation")
        t.setObjectName("PageTitle")
        s = QLabel("Teleport using verified CELL EditorIDs, set weather via WTHR FormIDs, and manage world controls.")
        s.setObjectName("PageSubtitle")
        root.addWidget(t)
        root.addWidget(s)

        # Quick utility toggles
        util_box = QGroupBox("World Toggles & Time")
        ulay = QHBoxLayout(util_box)
        ulay.setSpacing(8)
        for cmd_name, label in [
            ("tgm", "God Mode (tgm)"),
            ("tcl", "Collision (tcl)"),
            ("tfc", "Free Camera (tfc)"),
            ("tm", "Toggle HUD (tm)"),
        ]:
            b = QPushButton(label)
            b.clicked.connect(
                lambda _=False, c=cmd_name, lbl=label: self.commands_execute.emit(
                    [ToggleCommand(toggle_name=c, item_name=lbl)]
                )
            )
            ulay.addWidget(b)

        b_mm1 = QPushButton("Show Map Markers")
        b_mm1.clicked.connect(lambda: self.commands_execute.emit([MapMarkersCommand(show_all=True, item_name="Show Map Markers")]))
        ulay.addWidget(b_mm1)

        b_mm0 = QPushButton("Hide Map Markers")
        b_mm0.clicked.connect(lambda: self.commands_execute.emit([MapMarkersCommand(show_all=False, item_name="Hide Map Markers")]))
        ulay.addWidget(b_mm0)
        ulay.addStretch(1)
        root.addWidget(util_box)

        time_bar = QHBoxLayout()
        time_bar.addWidget(QLabel("Timescale:"))
        self.timescale_spin = QDoubleSpinBox()
        self.timescale_spin.setRange(0.0, 1000.0)
        self.timescale_spin.setValue(20.0)
        self.timescale_spin.setDecimals(1)
        time_bar.addWidget(self.timescale_spin)
        b_ts = QPushButton("Set Timescale")
        b_ts.clicked.connect(
            lambda: self.commands_execute.emit(
                [SetGlobalCommand(name="timescale", value=self.timescale_spin.value(), item_name="Timescale")]
            )
        )
        time_bar.addWidget(b_ts)

        time_bar.addSpacing(20)
        time_bar.addWidget(QLabel("Game Hour (0–23.9):"))
        self.hour_spin = QDoubleSpinBox()
        self.hour_spin.setRange(0.0, 23.9)
        self.hour_spin.setValue(12.0)
        self.hour_spin.setDecimals(1)
        time_bar.addWidget(self.hour_spin)
        b_hr = QPushButton("Set Time")
        b_hr.clicked.connect(
            lambda: self.commands_execute.emit(
                [SetGameHourCommand(hour=self.hour_spin.value(), item_name="Game Hour")]
            )
        )
        time_bar.addWidget(b_hr)
        time_bar.addStretch(1)
        root.addLayout(time_bar)

        tabs = QTabWidget()

        self.cell_browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["CELL"],
            category_options=[("Cells", "cell")],
            show_quantity=False,
            action_label="Queue Teleport (coc)",
            apply_label="Teleport to Cell (coc)",
        )
        self.cell_browser.queue_requested.connect(lambda items: self._dispatch_cells(items, False))
        self.cell_browser.execute_requested.connect(lambda items: self._dispatch_cells(items, True))
        tabs.addTab(self.cell_browser, "Locations / Cells")

        self.weather_browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["WTHR"],
            show_quantity=False,
            action_label="Queue Weather (fw)",
            apply_label="Force Weather (fw)",
        )
        self.weather_browser.queue_requested.connect(lambda items: self._dispatch_weather(items, False))
        self.weather_browser.execute_requested.connect(lambda items: self._dispatch_weather(items, True))
        tabs.addTab(self.weather_browser, "Weather")

        root.addWidget(tabs, stretch=1)

    def _dispatch_cells(self, items: list[tuple[RecordRow, int]], execute: bool) -> None:
        cmds = [
            CenterOnCellCommand(editor_id=r.editor_id, item_name=r.display_name)
            for r, _ in items
            if r.editor_id
        ]
        if cmds:
            (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def _dispatch_weather(self, items: list[tuple[RecordRow, int]], execute: bool) -> None:
        cmds = [ForceWeatherCommand(form_id=r.resolved_form_id, item_name=r.display_name) for r, _ in items]
        if cmds:
            (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def reload(self) -> None:
        self.cell_browser.reload_plugin_filter()
        self.cell_browser.refresh()
        self.weather_browser.reload_plugin_filter()
        self.weather_browser.refresh()
