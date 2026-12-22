"""Documented Win32 RegisterHotKey listener for toggling the in-game overlay.

Uses only `RegisterHotKey` / `UnregisterHotKey` and Qt's native `WM_HOTKEY` event filter.
Zero low-level keyboard hooks, zero DLL injection.
"""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes
from typing import Callable

from PySide6.QtCore import QAbstractNativeEventFilter

logger = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000

# Preset overlay toggle hotkeys (label, Win32 Virtual-Key code)
OVERLAY_HOTKEY_PRESETS: tuple[tuple[str, int], ...] = (
    ("F8", 0x77),
    ("F9", 0x78),
    ("F10", 0x79),
    ("F7", 0x76),
    ("F6", 0x75),
    ("Insert", 0x2D),
    ("Home", 0x24),
    ("End", 0x23),
)


class _WinHotkeyEventFilter(QAbstractNativeEventFilter):
    def __init__(self, hotkey_id: int, callback: Callable[[], None]) -> None:
        super().__init__()
        self.hotkey_id = hotkey_id
        self.callback = callback

    def nativeEventFilter(self, event_type, message):  # type: ignore[override]
        if sys.platform != "win32":
            return False, 0
        if event_type == b"windows_generic_MSG" or event_type == "windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
                try:
                    self.callback()
                except Exception:
                    logger.exception("Overlay hotkey callback failed")
                return True, 0
        return False, 0


class GlobalHotkeyManager:
    """Registers and unregisters a single Windows global hotkey cleanly."""

    HOTKEY_ID = 0x4443  # "DC"

    def __init__(self, qt_app, callback: Callable[[], None]) -> None:
        self._qt_app = qt_app
        self._callback = callback
        self._registered = False
        self._filter = _WinHotkeyEventFilter(self.HOTKEY_ID, callback)
        self.current_vk: int | None = None
        self.last_error: str = ""

    def register(self, vk: int) -> bool:
        self.unregister()
        if sys.platform != "win32":
            self.last_error = "Global hotkeys are only supported on Windows."
            return False
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        ctypes.set_last_error(0)
        ok = bool(user32.RegisterHotKey(None, self.HOTKEY_ID, MOD_NOREPEAT, int(vk)))
        if not ok:
            err = ctypes.get_last_error()
            self.last_error = f"RegisterHotKey failed for VK 0x{vk:02X} (Win32 error {err}). Hotkey may be in use."
            logger.warning(self.last_error)
            return False
        self._qt_app.installNativeEventFilter(self._filter)
        self._registered = True
        self.current_vk = int(vk)
        self.last_error = ""
        return True

    def unregister(self) -> None:
        if not self._registered:
            return
        try:
            self._qt_app.removeNativeEventFilter(self._filter)
        except Exception:
            pass
        if sys.platform == "win32":
            try:
                ctypes.WinDLL("user32").UnregisterHotKey(None, self.HOTKEY_ID)
            except Exception:
                pass
        self._registered = False
        self.current_vk = None
