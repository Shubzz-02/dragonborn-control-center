"""NPCs and creatures page clearly distinguishing BaseID (spawn) vs runtime ReferenceID (moveto)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import PlaceAtMeCommand, PlayerMoveToCommand
from database.models import RecordRow
from services.item_search import ItemSearchService
from ui.item_browser import ItemBrowserWidget
from ui.theme import PALETTE


class NpcsPage(QWidget):
    commands_queue = Signal(list)
    commands_execute = Signal(list)

    def __init__(self, search_service: ItemSearchService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        t = QLabel("NPCs & Creatures")
        t.setObjectName("PageTitle")
        s = QLabel(
            "Plugin NPC_ records provide BaseIDs (used with player.placeatme). "
            "Teleporting with player.moveto requires a runtime ReferenceID."
        )
        s.setObjectName("PageSubtitle")
        root.addWidget(t)
        root.addWidget(s)

        self.browser = ItemBrowserWidget(
            search_service=search_service,
            default_record_types=["NPC_"],
            show_quantity=True,
            show_actor_level=True,
            action_label="Queue Spawn (BaseID)",
            apply_label="Spawn at Player (BaseID)",
        )
        self.browser.qty_spin.setRange(1, 25)
        self.browser.queue_requested.connect(lambda items: self._dispatch_spawn(items, False))
        self.browser.execute_requested.connect(lambda items: self._dispatch_spawn(items, True))
        root.addWidget(self.browser, stretch=1)

        # Explicit ReferenceID teleport box
        ref_box = QGroupBox("Teleport to Placed NPC (Runtime ReferenceID)")
        rlay = QHBoxLayout(ref_box)
        note = QLabel("ReferenceID (not BaseID):")
        note.setStyleSheet(f"color: {PALETTE['gold']};")
        rlay.addWidget(note)
        self.ref_input = QLineEdit()
        self.ref_input.setPlaceholderText("Enter 8-hex runtime ReferenceID (e.g. from in-game console selection)")
        rlay.addWidget(self.ref_input, stretch=1)
        b_tp = QPushButton("player.moveto")
        b_tp.clicked.connect(self._teleport_ref)
        rlay.addWidget(b_tp)
        root.addWidget(ref_box)

    def _dispatch_spawn(self, items: list[tuple[RecordRow, int]], execute: bool) -> None:
        cmds = [
            PlaceAtMeCommand(
                form_id=r.resolved_form_id,
                count=min(25, max(1, qty)),
                item_name=f"{r.display_name} (BaseID)",
                category="npcs",
            )
            for r, qty in items
        ]
        (self.commands_execute if execute else self.commands_queue).emit(cmds)

    def _teleport_ref(self) -> None:
        ref = self.ref_input.text().strip()
        if ref:
            self.commands_execute.emit([PlayerMoveToCommand(reference_id=ref, item_name=f"Ref {ref}")])

    def reload(self) -> None:
        self.browser.reload_plugin_filter()
        self.browser.refresh()
