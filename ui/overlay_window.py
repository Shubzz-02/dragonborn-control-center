"""Frameless, always-on-top dark-fantasy overlay for quick in-game control (Borderless/Windowed)."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from commands.command_models import (
    SKILLS,
    AddItemCommand,
    AddPerkCommand,
    AddSpellCommand,
    BaseCommand,
    CenterOnCellCommand,
    ForceWeatherCommand,
    MapMarkersCommand,
    ModActorValueCommand,
    ModDragonSoulsCommand,
    PlaceAtMeCommand,
    RawConsoleCommand,
    SetActorValueCommand,
    SetGameHourCommand,
    SetGlobalCommand,
    TeachWordCommand,
    ToggleCommand,
    UnlockWordCommand,
)
from commands.command_validator import CommandValidator
from core.config import AppConfig
from database.models import RecordRow, SearchQuery
from services.history_service import HistoryService
from services.item_search import ItemSearchService
from services.preset_service import PresetService
from ui.theme import PALETTE


def build_commands_for_record(rec: RecordRow, quantity: int = 1) -> list[BaseCommand]:
    """Build the correct record-type-aware command(s) for any indexed SQLite record."""
    if rec.record_type == "SPEL":
        return [AddSpellCommand(form_id=rec.resolved_form_id, item_name=rec.display_name)]
    if rec.record_type == "PERK":
        return [AddPerkCommand(form_id=rec.resolved_form_id, item_name=rec.display_name)]
    if rec.record_type == "WOOP":
        return [
            TeachWordCommand(form_id=rec.resolved_form_id, item_name=rec.display_name),
            UnlockWordCommand(form_id=rec.resolved_form_id, item_name=rec.display_name),
        ]
    if rec.record_type == "SHOU":
        cmds: list[BaseCommand] = []
        for w in rec.metadata.get("words", []):
            if w.get("resolved") and w.get("word_form_id"):
                cmds.append(TeachWordCommand(form_id=w["word_form_id"], item_name=f"{rec.display_name} word"))
                cmds.append(UnlockWordCommand(form_id=w["word_form_id"], item_name=f"{rec.display_name} word"))
        return cmds
    if rec.record_type == "CELL":
        return [CenterOnCellCommand(editor_id=rec.editor_id, item_name=rec.display_name)] if rec.editor_id else []
    if rec.record_type == "WTHR":
        return [ForceWeatherCommand(form_id=rec.resolved_form_id, item_name=rec.display_name)]
    if rec.record_type == "NPC_":
        return [PlaceAtMeCommand(form_id=rec.resolved_form_id, count=min(25, max(1, quantity)), item_name=rec.display_name)]
    if rec.record_type in {"WEAP", "AMMO", "ARMO", "ALCH", "INGR", "SLGM", "MISC", "KEYM", "SCRL", "BOOK"}:
        return [
            AddItemCommand(
                form_id=rec.resolved_form_id,
                quantity=max(1, quantity),
                item_name=rec.display_name,
                category=rec.category,
                expected_record_type=rec.record_type,
            )
        ]
    return []


class OverlayWindow(QWidget):
    """Compact translucent floating companion positioned over Skyrim Borderless/Windowed."""

    execute_commands_requested = Signal(list)  # list[BaseCommand]
    open_main_requested = Signal()

    def __init__(
        self,
        config: AppConfig,
        search_service: ItemSearchService,
        history_service: HistoryService,
        preset_service: PresetService | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.search_service = search_service
        self.history_service = history_service
        self.preset_service = preset_service
        self._drag_offset: QPoint | None = None
        self._search_rows: list[RecordRow] = []
        self._fav_rows: list[dict] = []
        self._preset_rows: list[dict] = []

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setObjectName("OverlayWindow")
        self.resize(440, 560)
        self.move(36, 60)
        self.apply_opacity()

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(160)
        self._debounce.timeout.connect(self._run_search)

        self._build_ui()

    def apply_opacity(self) -> None:
        pct = max(50, min(100, int(self.config.overlay_opacity)))
        self.setWindowOpacity(pct / 100.0)

    def _build_ui(self) -> None:
        self.setStyleSheet(
            f"""
            QWidget#OverlayWindow {{
                background-color: {PALETTE['bg_panel']};
                border: 1.5px solid {PALETTE['gold']};
                border-radius: 6px;
            }}
            QFrame#OverlayHeader {{
                background-color: #12151a;
                border-bottom: 1px solid {PALETTE['border_strong']};
                border-top-left-radius: 5px;
                border-top-right-radius: 5px;
            }}
            """
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Draggable header bar
        header = QFrame()
        header.setObjectName("OverlayHeader")
        hlay = QHBoxLayout(header)
        hlay.setContentsMargins(10, 7, 8, 7)
        hlay.setSpacing(6)

        self.title_lbl = QLabel(f"DRAGONBORN OVERLAY  [{self.config.overlay_hotkey_label}]")
        self.title_lbl.setStyleSheet(
            f"font-family: 'Georgia', serif; color: {PALETTE['gold_bright']}; font-weight: 700; font-size: 12px;"
        )
        hlay.addWidget(self.title_lbl)
        hlay.addStretch(1)

        self.pin_check = QCheckBox("Keep open")
        self.pin_check.setChecked(not self.config.overlay_auto_hide)
        self.pin_check.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 11px;")
        hlay.addWidget(self.pin_check)

        b_main = QPushButton("Full UI")
        b_main.setFixedHeight(24)
        b_main.clicked.connect(self._open_main)
        hlay.addWidget(b_main)

        b_close = QPushButton("×")
        b_close.setFixedSize(26, 24)
        b_close.clicked.connect(self.hide)
        hlay.addWidget(b_close)
        outer.addWidget(header)

        # Body tabs
        body = QWidget()
        blay = QVBoxLayout(body)
        blay.setContentsMargins(8, 8, 8, 8)
        blay.setSpacing(6)

        tabs = QTabWidget()

        # Tab 1: Quick Character & Toggles
        quick_tab = QWidget()
        qlay = QVBoxLayout(quick_tab)
        qlay.setContentsMargins(8, 8, 8, 8)
        qlay.setSpacing(8)

        self.save_banner_lbl = QLabel("Save stats: press F5 (Quicksave) in Skyrim to refresh")
        self.save_banner_lbl.setStyleSheet(f"color: {PALETTE['gold']}; font-size: 11px;")
        self.save_banner_lbl.setWordWrap(True)
        qlay.addWidget(self.save_banner_lbl)

        attr_grid = QGridLayout()
        attr_grid.setSpacing(6)
        self.quick_spins: dict[str, QSpinBox] = {}
        for row_i, (av, label, default_val) in enumerate(
            [
                ("carryweight", "Carry Weight", 3000),
                ("health", "Health", 500),
                ("magicka", "Magicka", 500),
                ("stamina", "Stamina", 500),
                ("speedmult", "Speed %", 100),
            ]
        ):
            attr_grid.addWidget(QLabel(label), row_i, 0)
            sp = QSpinBox()
            sp.setRange(10, 100000)
            sp.setValue(default_val)
            attr_grid.addWidget(sp, row_i, 1)
            self.quick_spins[av] = sp

            b_set = QPushButton("Set")
            b_set.setObjectName("PrimaryButton")
            b_set.clicked.connect(
                lambda _=False, k=av, box=sp, lbl=label: self._dispatch(
                    [SetActorValueCommand(actor_value=k, value=float(box.value()), item_name=lbl)]
                )
            )
            attr_grid.addWidget(b_set, row_i, 2)

            b_add = QPushButton("+100")
            b_add.clicked.connect(
                lambda _=False, k=av, lbl=label: self._dispatch(
                    [ModActorValueCommand(actor_value=k, delta=100.0, item_name=lbl)]
                )
            )
            attr_grid.addWidget(b_add, row_i, 3)

        qlay.addLayout(attr_grid)

        # Quick toggles
        tgrid = QGridLayout()
        tgrid.setSpacing(6)
        toggle_defs = [
            ("God Mode (tgm)", ToggleCommand(toggle_name="tgm", item_name="God Mode")),
            ("Collision (tcl)", ToggleCommand(toggle_name="tcl", item_name="Collision")),
            ("Free Cam (tfc)", ToggleCommand(toggle_name="tfc", item_name="Free Cam")),
            ("Show Markers", MapMarkersCommand(show_all=True, item_name="Map Markers")),
            ("+5 Dragon Souls", ModDragonSoulsCommand(delta=5, item_name="Dragon Souls")),
            ("Noon (12:00)", SetGameHourCommand(hour=12.0, item_name="Noon")),
            ("Timescale 20", SetGlobalCommand(name="timescale", value=20.0, item_name="Timescale 20")),
            ("Timescale 5", SetGlobalCommand(name="timescale", value=5.0, item_name="Timescale 5")),
        ]
        for idx, (lbl, cmd) in enumerate(toggle_defs):
            b = QPushButton(lbl)
            b.clicked.connect(lambda _=False, c=cmd: self._dispatch([c]))
            tgrid.addWidget(b, idx // 2, idx % 2)
        qlay.addLayout(tgrid)

        # Quick Skill setter
        sk_row = QHBoxLayout()
        self.skill_combo = QComboBox()
        for key, label in SKILLS:
            self.skill_combo.addItem(label, key)
        sk_row.addWidget(self.skill_combo, stretch=1)
        self.skill_spin = QSpinBox()
        self.skill_spin.setRange(15, 1000)
        self.skill_spin.setValue(100)
        sk_row.addWidget(self.skill_spin)
        b_sk = QPushButton("Set Skill")
        b_sk.setObjectName("PrimaryButton")
        b_sk.clicked.connect(self._set_skill)
        sk_row.addWidget(b_sk)
        qlay.addLayout(sk_row)

        qlay.addStretch(1)
        tabs.addTab(quick_tab, "Quick")

        # Tab 2: Fast SQLite Item / Spell / Perk / Cell Search
        search_tab = QWidget()
        slay = QVBoxLayout(search_tab)
        slay.setContentsMargins(6, 6, 6, 6)
        slay.setSpacing(6)

        filter_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search indexed records (name, FormID, EdID)...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(lambda: self._debounce.start())
        filter_row.addWidget(self.search_input, stretch=2)

        self.type_combo = QComboBox()
        for lbl, val in [
            ("All", ""),
            ("Weapons", "WEAP"),
            ("Ammo", "AMMO"),
            ("Armour", "ARMO"),
            ("Potions", "ALCH"),
            ("Ingredients", "INGR"),
            ("Misc", "MISC"),
            ("Soul Gems", "SLGM"),
            ("Spells", "SPEL"),
            ("Perks", "PERK"),
            ("Words", "WOOP"),
            ("Cells", "CELL"),
            ("Weather", "WTHR"),
            ("NPCs", "NPC_"),
        ]:
            self.type_combo.addItem(lbl, val)
        self.type_combo.currentIndexChanged.connect(self._run_search)
        filter_row.addWidget(self.type_combo)
        slay.addLayout(filter_row)

        self.results_list = QListWidget()
        self.results_list.itemDoubleClicked.connect(lambda _: self._apply_selected_record())
        slay.addWidget(self.results_list, stretch=1)

        act_row = QHBoxLayout()
        act_row.addWidget(QLabel("Qty:"))
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 100000)
        self.qty_spin.setValue(1)
        act_row.addWidget(self.qty_spin)
        act_row.addStretch(1)
        b_apply_rec = QPushButton("Apply Selected")
        b_apply_rec.setObjectName("PrimaryButton")
        b_apply_rec.clicked.connect(self._apply_selected_record)
        act_row.addWidget(b_apply_rec)
        slay.addLayout(act_row)
        tabs.addTab(search_tab, "Search")

        # Tab 3: Launch Profiles / Presets
        prof_tab = QWidget()
        play = QVBoxLayout(prof_tab)
        play.setContentsMargins(6, 6, 6, 6)
        play.setSpacing(6)
        self.profile_list = QListWidget()
        self.profile_list.itemDoubleClicked.connect(lambda _: self._apply_selected_profile())
        play.addWidget(self.profile_list, stretch=1)
        b_run_prof = QPushButton("Apply Selected Profile")
        b_run_prof.setObjectName("PrimaryButton")
        b_run_prof.clicked.connect(self._apply_selected_profile)
        play.addWidget(b_run_prof)
        tabs.addTab(prof_tab, "Profiles")

        # Tab 4: Favourites / Recent
        fav_tab = QWidget()
        flay = QVBoxLayout(fav_tab)
        flay.setContentsMargins(6, 6, 6, 6)
        flay.setSpacing(6)
        self.fav_list = QListWidget()
        self.fav_list.itemDoubleClicked.connect(lambda _: self._apply_selected_fav())
        flay.addWidget(self.fav_list, stretch=1)
        b_run_fav = QPushButton("Run Selected Favourite")
        b_run_fav.setObjectName("PrimaryButton")
        b_run_fav.clicked.connect(self._apply_selected_fav)
        flay.addWidget(b_run_fav)
        tabs.addTab(fav_tab, "Favourites")

        blay.addWidget(tabs, stretch=1)
        hint = QLabel("Tip: Use Borderless Windowed mode so the overlay renders over Skyrim.")
        hint.setStyleSheet(f"color: {PALETTE['text_faint']}; font-size: 10px;")
        hint.setWordWrap(True)
        blay.addWidget(hint)
        outer.addWidget(body, stretch=1)

    def refresh_header_hotkey(self) -> None:
        self.title_lbl.setText(f"DRAGONBORN OVERLAY  [{self.config.overlay_hotkey_label}]")
        self.pin_check.setChecked(not self.config.overlay_auto_hide)
        self.apply_opacity()

    def apply_save_snapshot(self, snap) -> None:
        if snap is None:
            return
        a = snap.attributes
        parts = [f"{snap.player_name} Lvl {snap.player_level}"]
        if "health" in a:
            parts.append(f"HP {a['health']:g}")
        if "magicka" in a:
            parts.append(f"MP {a['magicka']:g}")
        if "stamina" in a:
            parts.append(f"SP {a['stamina']:g}")
        if "carryweight" in a:
            parts.append(f"CW {a['carryweight']:g}")
        self.save_banner_lbl.setText("  •  ".join(parts) + f"  ({snap.modified_time.split()[-1]})")

    def toggle_overlay(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.refresh_header_hotkey()
            self._reload_profiles()
            self._reload_favs()
            if not self._search_rows and not self.search_input.text():
                self._run_search()
            self.show()
            self.raise_()
            self.activateWindow()
            self.search_input.setFocus()

    def _dispatch(self, cmds: list[BaseCommand]) -> None:
        if not cmds:
            return
        auto_hide = not self.pin_check.isChecked()
        if auto_hide:
            self.hide()
        # Small delay lets Windows return focus to Skyrim cleanly before sending console input.
        QTimer.singleShot(110 if auto_hide else 20, lambda: self.execute_commands_requested.emit(cmds))

    def _set_skill(self) -> None:
        key = self.skill_combo.currentData()
        label = self.skill_combo.currentText()
        if key:
            self._dispatch([SetActorValueCommand(actor_value=str(key), value=float(self.skill_spin.value()), item_name=label, category="skills")])

    def _run_search(self) -> None:
        rec_type = self.type_combo.currentData()
        rows, _ = self.search_service.search(
            SearchQuery(
                text=self.search_input.text(),
                record_types=[str(rec_type)] if rec_type else [],
                resolved_only=True,
                limit=80,
            )
        )
        self._search_rows = rows
        self.results_list.clear()
        for r in rows:
            item = QListWidgetItem(f"{r.display_name}  [{r.record_type} | {r.resolved_form_id}]")
            self.results_list.addItem(item)

    def _apply_selected_record(self) -> None:
        idx = self.results_list.currentRow()
        if 0 <= idx < len(self._search_rows):
            rec = self._search_rows[idx]
            cmds = build_commands_for_record(rec, quantity=self.qty_spin.value())
            self._dispatch(cmds)

    def _reload_profiles(self) -> None:
        if self.preset_service is None:
            self._preset_rows = []
            self.profile_list.clear()
            return
        self._preset_rows = self.preset_service.list_presets()
        startup = self.config.startup_preset_name.strip().lower()
        self.profile_list.clear()
        for p in self._preset_rows:
            prefix = "★ " if startup and p["name"].strip().lower() == startup else ""
            desc = f" — {p['description']}" if p.get("description") else ""
            self.profile_list.addItem(f"{prefix}{p['name']}{desc}")

    def _apply_selected_profile(self) -> None:
        if self.preset_service is None:
            return
        idx = self.profile_list.currentRow()
        if 0 <= idx < len(self._preset_rows):
            preset = self._preset_rows[idx]
            validator = CommandValidator(
                max_quantity=self.config.max_quantity,
                allowlisted_commands=self.config.allowlisted_commands,
            )
            cmds = self.preset_service.build_commands(preset, validator=validator)
            self._dispatch(cmds)

    def _reload_favs(self) -> None:
        self._fav_rows = self.history_service.list_favourite_commands()
        self.fav_list.clear()
        for f in self._fav_rows:
            self.fav_list.addItem(f"{f['label']}  ({f['command_text']})")

    def _apply_selected_fav(self) -> None:
        idx = self.fav_list.currentRow()
        if 0 <= idx < len(self._fav_rows):
            f = self._fav_rows[idx]
            self._dispatch([RawConsoleCommand(command_text=f["command_text"], item_name=f["label"], category=f["category"])])

    def _open_main(self) -> None:
        self.hide()
        self.open_main_requested.emit()

    # Drag support on header region
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 40:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)
