"""FIFO command execution queue with validation, dry-run, cancellation, and history logging."""

from __future__ import annotations

import threading
import time
from typing import Callable

from commands.command_builder import CommandBuilder
from commands.command_models import BaseCommand, ExecutionStatus, QueuedCommand
from commands.command_validator import CommandValidator
from commands.windows_controller import WindowsInputController
from core.config import AppConfig
from database.repository import DatabaseRepository


class CommandQueue:
    """Manages pending actions and executes them cleanly through builder -> validator -> controller."""

    def __init__(
        self,
        config: AppConfig,
        repository: DatabaseRepository,
        controller: WindowsInputController,
    ) -> None:
        self.config = config
        self.repository = repository
        self.controller = controller
        self.builder = CommandBuilder()
        self._lock = threading.RLock()
        self._items: list[QueuedCommand] = []
        self._stop_event = threading.Event()

    def _make_validator(self) -> CommandValidator:
        return CommandValidator(
            max_quantity=self.config.max_quantity,
            allowlisted_commands=self.config.allowlisted_commands,
        )

    def prepare(self, cmd: BaseCommand) -> QueuedCommand:
        qc = QueuedCommand(command=cmd, status=ExecutionStatus.PREPARED)
        validator = self._make_validator()
        res = validator.validate(cmd)
        if not res.valid:
            qc.status = ExecutionStatus.FAILED
            qc.error_message = " ".join(res.errors)
            return qc
        try:
            qc.command_text = self.builder.build(cmd)
        except Exception as exc:
            qc.status = ExecutionStatus.FAILED
            qc.error_message = str(exc)
            return qc
        qc.status = ExecutionStatus.VALIDATED
        qc.warnings = res.warnings
        return qc

    def enqueue(self, cmd: BaseCommand) -> QueuedCommand:
        qc = self.prepare(cmd)
        with self._lock:
            self._items.append(qc)
        return qc

    def enqueue_many(self, cmds: list[BaseCommand]) -> list[QueuedCommand]:
        return [self.enqueue(c) for c in cmds]

    def list_items(self) -> list[QueuedCommand]:
        with self._lock:
            return list(self._items)

    def remove_at(self, index: int) -> None:
        with self._lock:
            if 0 <= index < len(self._items):
                self._items.pop(index)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def count(self) -> int:
        with self._lock:
            return len(self._items)

    def request_stop(self) -> None:
        self._stop_event.set()

    def execute_single(self, cmd: BaseCommand, dry_run: bool | None = None) -> QueuedCommand:
        qc = self.prepare(cmd)
        use_dry = self.config.dry_run if dry_run is None else dry_run
        qc.dry_run = use_dry
        if qc.status == ExecutionStatus.FAILED:
            self._record_history(qc)
            return qc

        dispatch = self.controller.send_command(qc.command_text, dry_run=use_dry)
        qc.status = dispatch.status
        qc.target_window = dispatch.target_window
        qc.error_message = dispatch.error_message
        self._record_history(qc)
        if cmd.form_id and cmd.item_name and qc.status != ExecutionStatus.FAILED:
            self.repository.record_recent_item(cmd.form_id, cmd.item_name, "", cmd.category)
        return qc

    def execute_all(
        self,
        dry_run: bool | None = None,
        progress_cb: Callable[[int, int, QueuedCommand], None] | None = None,
        clear_completed: bool = True,
    ) -> list[QueuedCommand]:
        self._stop_event.clear()
        with self._lock:
            pending = list(self._items)

        use_dry = self.config.dry_run if dry_run is None else dry_run
        results: list[QueuedCommand] = []
        delay_s = max(0.0, self.config.between_commands_delay_ms / 1000.0)
        total = len(pending)

        for idx, qc in enumerate(pending, start=1):
            if self._stop_event.is_set():
                break
            qc.dry_run = use_dry
            if qc.status == ExecutionStatus.FAILED:
                self._record_history(qc)
                results.append(qc)
                if progress_cb:
                    progress_cb(idx, total, qc)
                continue

            dispatch = self.controller.send_command(qc.command_text, dry_run=use_dry)
            qc.status = dispatch.status
            qc.target_window = dispatch.target_window
            qc.error_message = dispatch.error_message
            self._record_history(qc)
            if qc.command.form_id and qc.command.item_name and qc.status != ExecutionStatus.FAILED:
                self.repository.record_recent_item(
                    qc.command.form_id, qc.command.item_name, "", qc.command.category
                )
            results.append(qc)
            if progress_cb:
                progress_cb(idx, total, qc)
            if idx < total and delay_s > 0 and not use_dry:
                time.sleep(delay_s)

        if clear_completed:
            completed_ids = {id(r) for r in results if r.status != ExecutionStatus.FAILED}
            with self._lock:
                self._items = [item for item in self._items if id(item) not in completed_ids]

        return results

    def _record_history(self, qc: QueuedCommand) -> None:
        self.repository.add_history(
            command_text=qc.command_text or type(qc.command).__name__,
            command_type=type(qc.command).__name__,
            category=qc.command.category,
            status=qc.status.value,
            item_name=qc.command.item_name,
            resolved_form_id=qc.command.form_id,
            quantity=qc.command.quantity,
            target_game="Skyrim AE (Mock)" if self.config.mock_mode else "Skyrim AE",
            target_window=qc.target_window,
            dry_run=qc.dry_run,
            error_message=qc.error_message,
        )
