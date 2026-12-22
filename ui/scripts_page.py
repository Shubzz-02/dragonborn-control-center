"""Custom Skyrim console script editor with syntax highlighting, allowlist validation, and safe execution."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRegularExpression, Signal
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from commands.command_validator import CommandValidator
from commands.script_engine import parse_and_validate_script
from core.config import AppConfig
from database.repository import DatabaseRepository
from ui.theme import PALETTE


class ConsoleScriptHighlighter(QSyntaxHighlighter):
    """Lightweight syntax highlighter for Skyrim console scripts."""

    def __init__(self, doc) -> None:
        super().__init__(doc)
        self._rules: list[tuple[QRegularExpression, QTextCharFormat]] = []

        fmt_cmd = QTextCharFormat()
        fmt_cmd.setForeground(QColor(PALETTE["gold_bright"]))
        fmt_cmd.setFontWeight(QFont.Weight.Bold)
        self._rules.append((QRegularExpression(r"^\s*[A-Za-z_][A-Za-z0-9_.]*"), fmt_cmd))

        fmt_hex = QTextCharFormat()
        fmt_hex.setForeground(QColor(PALETTE["info"]))
        self._rules.append((QRegularExpression(r"\b[0-9A-Fa-f]{6,8}\b"), fmt_hex))

        fmt_num = QTextCharFormat()
        fmt_num.setForeground(QColor("#8fc99e"))
        self._rules.append((QRegularExpression(r"\b\d+(?:\.\d+)?\b"), fmt_num))

        fmt_comment = QTextCharFormat()
        fmt_comment.setForeground(QColor(PALETTE["text_faint"]))
        fmt_comment.setFontItalic(True)
        self._rules.append((QRegularExpression(r"^\s*[#;].*$"), fmt_comment))

    def highlightBlock(self, text: str) -> None:
        for pattern, fmt in self._rules:
            it = pattern.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), fmt)


class ScriptsPage(QWidget):
    execute_script_requested = Signal(list, bool)  # list[RawConsoleCommand], dry_run
    stop_requested = Signal()

    def __init__(
        self,
        config: AppConfig,
        repository: DatabaseRepository,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.repository = repository
        self._saved: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        t = QLabel("Custom Commands & Scripts")
        t.setObjectName("PageTitle")
        s = QLabel(
            "Only allowlisted Skyrim console commands are accepted. "
            "Command chaining, shell calls (CMD/PowerShell), and invalid FormIDs are blocked."
        )
        s.setObjectName("PageSubtitle")
        root.addWidget(t)
        root.addWidget(s)

        splitter = QSplitter()

        # Left saved script list
        left = QWidget()
        llay = QVBoxLayout(left)
        llay.setContentsMargins(0, 0, 6, 0)
        lbl = QLabel("SAVED SCRIPTS")
        lbl.setObjectName("StatLabel")
        llay.addWidget(lbl)
        self.script_list = QListWidget()
        self.script_list.currentRowChanged.connect(self._load_selected_saved)
        llay.addWidget(self.script_list, stretch=1)

        sbtns = QHBoxLayout()
        b_save_db = QPushButton("Save")
        b_save_db.clicked.connect(self._save_to_db)
        sbtns.addWidget(b_save_db)
        b_del_db = QPushButton("Delete")
        b_del_db.setObjectName("DangerButton")
        b_del_db.clicked.connect(self._delete_saved)
        sbtns.addWidget(b_del_db)
        llay.addLayout(sbtns)

        fbtns = QHBoxLayout()
        b_open = QPushButton("Load File...")
        b_open.clicked.connect(self._load_file)
        fbtns.addWidget(b_open)
        b_exp = QPushButton("Save File...")
        b_exp.clicked.connect(self._save_file)
        fbtns.addWidget(b_exp)
        llay.addLayout(fbtns)
        splitter.addWidget(left)

        # Right editor + validation
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(6, 0, 0, 0)
        self.editor = QPlainTextEdit()
        self.editor.setFont(QFont("Consolas", 11))
        self.editor.setPlaceholderText(
            "# Example console script (comments start with # or ;)\n"
            "# Paste resolved FormIDs discovered by the scanner:\n"
            "# player.setav health 500\n"
        )
        self._highlighter = ConsoleScriptHighlighter(self.editor.document())
        rlay.addWidget(self.editor, stretch=3)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        rlay.addWidget(self.progress)

        self.validation_out = QTextEdit()
        self.validation_out.setReadOnly(True)
        self.validation_out.setMaximumHeight(130)
        self.validation_out.setPlaceholderText("Validation results and warnings appear here.")
        rlay.addWidget(self.validation_out, stretch=1)

        action_bar = QHBoxLayout()
        b_val = QPushButton("Validate")
        b_val.clicked.connect(lambda: self._validate(self.editor.toPlainText()))
        action_bar.addWidget(b_val)

        b_dry = QPushButton("Dry Run All")
        b_dry.clicked.connect(lambda: self._run(selected_only=False, dry_run=True))
        action_bar.addWidget(b_dry)

        b_sel = QPushButton("Run Selected Lines")
        b_sel.clicked.connect(lambda: self._run(selected_only=True, dry_run=False))
        action_bar.addWidget(b_sel)

        b_run = QPushButton("Run Script")
        b_run.setObjectName("PrimaryButton")
        b_run.clicked.connect(lambda: self._run(selected_only=False, dry_run=False))
        action_bar.addWidget(b_run)

        b_stop = QPushButton("Stop")
        b_stop.setObjectName("DangerButton")
        b_stop.clicked.connect(self.stop_requested.emit)
        action_bar.addWidget(b_stop)
        action_bar.addStretch(1)
        rlay.addLayout(action_bar)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        root.addWidget(splitter, stretch=1)

        self.reload()

    def reload(self) -> None:
        self._saved = self.repository.get_scripts()
        self.script_list.clear()
        for row in self._saved:
            self.script_list.addItem(row["name"])

    def _validate(self, text: str) -> list:
        validator = CommandValidator(
            max_quantity=self.config.max_quantity,
            allowlisted_commands=self.config.allowlisted_commands,
        )
        parsed = parse_and_validate_script(text, validator)
        msgs: list[str] = []
        valid_cmds = 0
        err_count = 0
        for line in parsed:
            if line.is_blank or line.is_comment:
                continue
            if not line.valid:
                err_count += 1
                msgs.append(f"Line {line.line_number} ERROR: {' '.join(line.errors)}  [{line.raw_text}]")
            else:
                valid_cmds += 1
                if line.warnings:
                    msgs.append(f"Line {line.line_number} WARN: {' '.join(line.warnings)}")
                if line.requires_confirmation:
                    msgs.append(f"Line {line.line_number} CONFIRM: Advanced command '{line.raw_text}'")
        summary = f"Validated {valid_cmds} command(s), {err_count} error(s)."
        self.validation_out.setPlainText("\n".join([summary, *msgs]))
        return parsed

    def _run(self, selected_only: bool, dry_run: bool) -> None:
        if selected_only:
            cursor = self.editor.textCursor()
            text = cursor.selectedText().replace("\u2029", "\n")
            if not text.strip():
                text = cursor.block().text()
        else:
            text = self.editor.toPlainText()

        parsed = self._validate(text)
        errors = [p for p in parsed if not p.valid]
        if errors:
            QMessageBox.warning(
                self,
                "Script Validation Failed",
                f"Fix {len(errors)} validation error(s) before running this script.",
            )
            return

        cmds = [p.to_command() for p in parsed if not p.is_blank and not p.is_comment]
        if not cmds:
            return

        if not dry_run and self.config.confirm_advanced_commands and any(c.requires_confirmation for c in cmds):
            resp = QMessageBox.question(
                self,
                "Confirm Advanced Commands",
                "This script contains advanced commands (spawn, teleport, map markers, level, etc.). Continue?",
            )
            if resp != QMessageBox.StandardButton.Yes:
                return

        self.execute_script_requested.emit(cmds, dry_run)

    def set_progress(self, current: int, total: int) -> None:
        self.progress.setValue(int((current / max(total, 1)) * 100))

    def _load_selected_saved(self, idx: int) -> None:
        if 0 <= idx < len(self._saved):
            self.editor.setPlainText(self._saved[idx]["content"])

    def _save_to_db(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Script", "Script name:")
        if ok and name.strip():
            self.repository.save_script(name.strip(), self.editor.toPlainText())
            self.reload()

    def _delete_saved(self) -> None:
        idx = self.script_list.currentRow()
        if 0 <= idx < len(self._saved):
            self.repository.delete_script(self._saved[idx]["name"])
            self.reload()

    def _load_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load Script", "", "Text / Script Files (*.txt *.bat *.dcc);;All Files (*.*)")
        if path:
            self.editor.setPlainText(Path(path).read_text(encoding="utf-8", errors="replace"))

    def _save_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save Script", "script.txt", "Text Files (*.txt);;All Files (*.*)")
        if path:
            Path(path).write_text(self.editor.toPlainText(), encoding="utf-8")
