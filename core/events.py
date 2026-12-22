"""Lightweight thread-safe publish/subscribe event bus."""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any, Callable

EventHandler = Callable[[dict[str, Any]], None]


class EventBus:
    """Decoupled in-process event dispatcher."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        with self._lock:
            if handler not in self._subscribers[event_name]:
                self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: EventHandler) -> None:
        with self._lock:
            handlers = self._subscribers.get(event_name)
            if handlers and handler in handlers:
                handlers.remove(handler)

    def emit(self, event_name: str, payload: dict[str, Any] | None = None) -> None:
        with self._lock:
            handlers = list(self._subscribers.get(event_name, ()))
        data = payload or {}
        for handler in handlers:
            try:
                handler(data)
            except Exception:
                # Keep bus resilient if a subscriber raises.
                import logging

                logging.getLogger(__name__).exception(
                    "Event handler failed for '%s'", event_name
                )
