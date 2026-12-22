"""Documented Win32 keyboard automation controller targeting Skyrim's developer console.

Safety guarantees:
- Only uses documented Win32 APIs (`EnumWindows`, `GetForegroundWindow`, `SendInput`,
  `SetForegroundWindow`, `MapVirtualKeyW`, `VkKeyScanW`, clipboard APIs).
- Zero DLL injection, zero memory access, zero executable patching.
- Auto-detection strictly matches game executable names (never File Explorer or browsers).
- Verifies target foreground window strictly before dispatching keystrokes.
- Checks every `SendInput` return value so OS rejections fail loudly instead of silently.
- Never claims a console command succeeded inside the game — reports `Unconfirmed`.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass

from commands.command_models import ExecutionStatus
from core.config import AppConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    pid: int
    process_name: str


@dataclass(frozen=True)
class DispatchResult:
    status: ExecutionStatus
    target_window: str
    error_message: str = ""


if sys.platform == "win32":
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    TOKEN_QUERY = 0x0008
    TOKEN_ELEVATION_CLASS = 20

    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL

    INPUT_KEYBOARD = 1
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_SCANCODE = 0x0008

    MAPVK_VK_TO_VSC = 0
    VK_SHIFT = 0x10
    VK_LSHIFT = 0xA0
    VK_RETURN = 0x0D
    VK_CONTROL = 0x11
    VK_V = 0x56
    SCAN_LSHIFT = 0x2A
    SCAN_RETURN = 0x1C
    SCAN_LCTRL = 0x1D
    SCAN_V = 0x2F

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SW_RESTORE = 9

    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        # All three members MUST be present so sizeof(INPUT) == 40 on x64 Windows (28 on x86).
        _fields_ = [
            ("mi", MOUSEINPUT),
            ("ki", KEYBDINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("union", _INPUT_UNION),
        ]

    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.MapVirtualKeyW.restype = wintypes.UINT
    user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
    user32.VkKeyScanW.restype = ctypes.c_short
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL

    _EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _get_process_name(pid: int) -> str:
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                full = buf.value
                return full.rsplit("\\", 1)[-1]
            return ""
        finally:
            kernel32.CloseHandle(handle)

    def list_windows(
        title_filter: str = "",
        process_names: list[str] | None = None,
        strict_process_match: bool = False,
    ) -> list[WindowInfo]:
        results: list[WindowInfo] = []
        title_low = title_filter.strip().lower()
        proc_set = {p.lower() for p in (process_names or []) if p.strip()}

        def callback(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            if not title:
                return True
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            proc_name = _get_process_name(pid.value)

            if strict_process_match:
                match = bool(proc_set and proc_name.lower() in proc_set)
            elif proc_set:
                match = proc_name.lower() in proc_set
            elif title_low:
                match = title_low in title.lower()
            else:
                match = True

            if match:
                results.append(WindowInfo(hwnd=int(hwnd), title=title, pid=int(pid.value), process_name=proc_name))
            return True

        user32.EnumWindows(_EnumWindowsProc(callback), 0)
        return results

    def _send_one(inp: INPUT) -> None:
        arr = (INPUT * 1)(inp)
        ctypes.set_last_error(0)
        sent = int(user32.SendInput(1, arr, ctypes.sizeof(INPUT)))
        if sent != 1:
            err = ctypes.get_last_error()
            raise RuntimeError(
                f"Win32 SendInput failed (sent={sent}, last_error={err}, sizeof_INPUT={ctypes.sizeof(INPUT)}). "
                "Ensure Skyrim is not running elevated (as Administrator) above Dragonborn Control Center."
            )

    def _key_event(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
        inp = INPUT()
        inp.type = INPUT_KEYBOARD
        inp.union.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
        return inp

    def _tap_scancode(scan: int, hold_s: float = 0.035, extended: bool = False) -> None:
        base_flags = KEYEVENTF_SCANCODE | (KEYEVENTF_EXTENDEDKEY if extended else 0)
        _send_one(_key_event(vk=0, scan=scan, flags=base_flags))
        time.sleep(hold_s)
        _send_one(_key_event(vk=0, scan=scan, flags=base_flags | KEYEVENTF_KEYUP))

    def _tap_vk(vk: int, hold_s: float = 0.035) -> None:
        scan = int(user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC))
        _send_one(_key_event(vk=vk, scan=scan, flags=0))
        time.sleep(hold_s)
        _send_one(_key_event(vk=vk, scan=scan, flags=KEYEVENTF_KEYUP))

    def _type_scancodes(text: str, hold_s: float = 0.018, gap_s: float = 0.014) -> None:
        """Type ASCII text using DirectInput hardware scan codes (works in vanilla Skyrim SE/AE)."""
        for ch in text:
            vk_packed = int(user32.VkKeyScanW(ch))
            if vk_packed == -1:
                # Fallback to unicode for characters unmapped on current keyboard layout
                code = ord(ch)
                _send_one(_key_event(vk=0, scan=code, flags=KEYEVENTF_UNICODE))
                time.sleep(hold_s)
                _send_one(_key_event(vk=0, scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
                time.sleep(gap_s)
                continue

            vk = vk_packed & 0xFF
            shift_state = (vk_packed >> 8) & 0xFF
            scan = int(user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC))
            if scan == 0:
                _tap_vk(vk, hold_s=hold_s)
                time.sleep(gap_s)
                continue

            needs_shift = bool(shift_state & 1)
            if needs_shift:
                _send_one(_key_event(vk=0, scan=SCAN_LSHIFT, flags=KEYEVENTF_SCANCODE))
                time.sleep(0.012)

            _tap_scancode(scan, hold_s=hold_s)

            if needs_shift:
                time.sleep(0.012)
                _send_one(_key_event(vk=0, scan=SCAN_LSHIFT, flags=KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP))

            time.sleep(gap_s)

    def _type_unicode(text: str, hold_s: float = 0.012, gap_s: float = 0.010) -> None:
        for ch in text:
            code = ord(ch)
            _send_one(_key_event(vk=0, scan=code, flags=KEYEVENTF_UNICODE))
            time.sleep(hold_s)
            _send_one(_key_event(vk=0, scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
            time.sleep(gap_s)

    def _paste_via_clipboard(text: str) -> None:
        previous_text: str | None = None
        if user32.OpenClipboard(0):
            try:
                h_prev = user32.GetClipboardData(CF_UNICODETEXT)
                if h_prev:
                    ptr = kernel32.GlobalLock(h_prev)
                    if ptr:
                        try:
                            previous_text = ctypes.wstring_at(ptr)
                        finally:
                            kernel32.GlobalUnlock(h_prev)
            finally:
                user32.CloseClipboard()

        def set_clipboard(value: str) -> bool:
            if not user32.OpenClipboard(0):
                return False
            try:
                user32.EmptyClipboard()
                encoded = (value + "\x00").encode("utf-16-le")
                h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
                if not h_mem:
                    return False
                ptr = kernel32.GlobalLock(h_mem)
                if not ptr:
                    kernel32.GlobalFree(h_mem)
                    return False
                ctypes.memmove(ptr, encoded, len(encoded))
                kernel32.GlobalUnlock(h_mem)
                user32.SetClipboardData(CF_UNICODETEXT, h_mem)
                return True
            finally:
                user32.CloseClipboard()

        if not set_clipboard(text):
            raise RuntimeError("Could not open Windows clipboard for command paste.")

        _send_one(_key_event(vk=0, scan=SCAN_LCTRL, flags=KEYEVENTF_SCANCODE))
        time.sleep(0.025)
        _tap_scancode(SCAN_V, hold_s=0.03)
        time.sleep(0.025)
        _send_one(_key_event(vk=0, scan=SCAN_LCTRL, flags=KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP))
        time.sleep(0.06)

        if previous_text is not None:
            try:
                set_clipboard(previous_text)
            except Exception:
                pass

    def _get_foreground_hwnd() -> int:
        return int(user32.GetForegroundWindow() or 0)

    def is_current_process_elevated() -> bool:
        """Return True if the current process holds an elevated Administrator token."""
        tok = wintypes.HANDLE()
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(tok)):
            return False
        try:
            elev = wintypes.DWORD(0)
            ret = wintypes.DWORD(0)
            if advapi32.GetTokenInformation(tok, TOKEN_ELEVATION_CLASS, ctypes.byref(elev), ctypes.sizeof(elev), ctypes.byref(ret)):
                return bool(elev.value)
            return False
        finally:
            kernel32.CloseHandle(tok)

    def is_process_elevated(pid: int) -> bool | None:
        """Return True/False if target PID elevation can be queried, or None if inaccessible."""
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        try:
            tok = wintypes.HANDLE()
            if not advapi32.OpenProcessToken(handle, TOKEN_QUERY, ctypes.byref(tok)):
                return None
            try:
                elev = wintypes.DWORD(0)
                ret = wintypes.DWORD(0)
                if advapi32.GetTokenInformation(tok, TOKEN_ELEVATION_CLASS, ctypes.byref(elev), ctypes.sizeof(elev), ctypes.byref(ret)):
                    return bool(elev.value)
                return None
            finally:
                kernel32.CloseHandle(tok)
        finally:
            kernel32.CloseHandle(handle)

    def _bring_to_front(hwnd: int) -> bool:
        try:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
                time.sleep(0.15)

            cur_tid = kernel32.GetCurrentThreadId()
            fg_hwnd = _get_foreground_hwnd()
            fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
            tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)

            attached_fg = False
            attached_tgt = False
            try:
                if fg_tid and fg_tid != cur_tid:
                    attached_fg = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
                if tgt_tid and tgt_tid != cur_tid and tgt_tid != fg_tid:
                    attached_tgt = bool(user32.AttachThreadInput(cur_tid, tgt_tid, True))
                user32.SetForegroundWindow(hwnd)
            finally:
                if attached_tgt:
                    user32.AttachThreadInput(cur_tid, tgt_tid, False)
                if attached_fg:
                    user32.AttachThreadInput(cur_tid, fg_tid, False)

            time.sleep(0.28)
            return _get_foreground_hwnd() == hwnd
        except Exception as exc:
            logger.warning("Could not focus hwnd %s: %s", hwnd, exc)
            return False

else:

    class INPUT(ctypes.Structure):  # type: ignore[no-redef]
        _fields_ = [("dummy", ctypes.c_uint32)]

    def list_windows(
        title_filter: str = "",
        process_names: list[str] | None = None,
        strict_process_match: bool = False,
    ) -> list[WindowInfo]:
        return []

    def _tap_vk(vk: int, hold_s: float = 0.035) -> None:
        raise RuntimeError("Windows automation is only available on Windows.")

    def _tap_scancode(scan: int, hold_s: float = 0.035, extended: bool = False) -> None:
        raise RuntimeError("Windows automation is only available on Windows.")

    def _type_scancodes(text: str, hold_s: float = 0.018, gap_s: float = 0.014) -> None:
        raise RuntimeError("Windows automation is only available on Windows.")

    def _type_unicode(text: str, hold_s: float = 0.012, gap_s: float = 0.010) -> None:
        raise RuntimeError("Windows automation is only available on Windows.")

    def _paste_via_clipboard(text: str) -> None:
        raise RuntimeError("Windows automation is only available on Windows.")

    def _get_foreground_hwnd() -> int:
        return 0

    def is_current_process_elevated() -> bool:
        return False

    def is_process_elevated(pid: int) -> bool | None:
        return False

    def _bring_to_front(hwnd: int) -> bool:
        return False


class WindowsInputController:
    """Dispatches validated console commands to a selected Skyrim window."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.selected_hwnd: int | None = None
        self.selected_title: str = ""

    def find_target_windows(self) -> list[WindowInfo]:
        # Strictly match actual game executable names so File Explorer or browser
        # windows containing "Skyrim" in their title are NEVER targeted automatically.
        return list_windows(
            title_filter="",
            process_names=self.config.target_process_names,
            strict_process_match=True,
        )

    def find_all_visible_windows(self) -> list[WindowInfo]:
        return list_windows(title_filter="", process_names=[])

    def set_target_window(self, info: WindowInfo | None) -> None:
        if info is None:
            self.selected_hwnd = None
            self.selected_title = ""
        else:
            self.selected_hwnd = info.hwnd
            self.selected_title = f"{info.title} ({info.process_name})" if info.process_name else info.title

    def resolve_target(self) -> WindowInfo | None:
        if self.selected_hwnd is not None:
            for win in self.find_all_visible_windows():
                if win.hwnd == self.selected_hwnd:
                    return win
            self.selected_hwnd = None
            self.selected_title = ""
        matches = self.find_target_windows()
        return matches[0] if matches else None

    def send_command(self, command_text: str, dry_run: bool | None = None) -> DispatchResult:
        use_dry = self.config.dry_run if dry_run is None else dry_run
        if use_dry:
            return DispatchResult(
                status=ExecutionStatus.VALIDATED,
                target_window="DRY RUN",
            )

        if sys.platform != "win32":
            return DispatchResult(
                status=ExecutionStatus.FAILED,
                target_window="",
                error_message="Windows input automation is only supported on Windows 10/11.",
            )

        target = self.resolve_target()
        if target is None:
            return DispatchResult(
                status=ExecutionStatus.FAILED,
                target_window="",
                error_message=(
                    "No running Skyrim process window (SkyrimSE.exe / SkyrimAE.exe / Skyrim.exe) was found. "
                    "Launch Skyrim or select the game window manually in Settings."
                ),
            )

        label = f"{target.title} ({target.process_name})" if target.process_name else target.title

        # Detect Windows UIPI mismatch (non-elevated app -> elevated Skyrim process).
        # Windows silently drops SendInput across integrity levels while returning success!
        target_elev = is_process_elevated(target.pid)
        if target_elev is True and not is_current_process_elevated():
            return DispatchResult(
                status=ExecutionStatus.FAILED,
                target_window=label,
                error_message=(
                    f"'{label}' is running as Administrator, but Dragonborn Control Center is not. "
                    "Windows blocks keyboard input (UIPI) from non-admin apps into elevated games. "
                    "Restart Dragonborn Control Center as Administrator (or click 'Restart as Admin' on the Dashboard)."
                ),
            )

        if _get_foreground_hwnd() != target.hwnd:
            focused = _bring_to_front(target.hwnd)
            if self.config.require_foreground_focus and not focused:
                return DispatchResult(
                    status=ExecutionStatus.FAILED,
                    target_window=label,
                    error_message=(
                        f"Could not focus target window '{label}'. "
                        "Refusing to send keystrokes to an unintended window."
                    ),
                )

        try:
            open_delay = max(0.10, self.config.console_open_delay_ms / 1000.0)
            type_delay = max(0.02, self.config.command_type_delay_ms / 1000.0)
            submit_delay = max(0.08, self.config.command_submit_delay_ms / 1000.0)

            # Open developer console
            self._press_console_key()
            time.sleep(open_delay)

            # Re-verify foreground right before injecting command text
            if self.config.require_foreground_focus and _get_foreground_hwnd() != target.hwnd:
                return DispatchResult(
                    status=ExecutionStatus.FAILED,
                    target_window=label,
                    error_message="Target window lost focus while opening console. Aborted.",
                )

            method = self.config.input_method
            if method == "clipboard":
                _paste_via_clipboard(command_text)
            elif method == "unicode":
                _type_unicode(command_text)
            else:
                _type_scancodes(command_text)
            time.sleep(type_delay)

            # Submit command (hardware scan code works reliably in DirectInput games)
            if self.config.use_scan_code or method == "scancode":
                _tap_scancode(SCAN_RETURN, hold_s=0.04)
            else:
                _tap_vk(VK_RETURN, hold_s=0.04)
            time.sleep(submit_delay)

            if self.config.console_close_after_send:
                self._press_console_key()
                time.sleep(0.08)

            return DispatchResult(
                status=ExecutionStatus.UNCONFIRMED,
                target_window=label,
            )
        except Exception as exc:
            logger.exception("Failed sending command to %s", label)
            return DispatchResult(
                status=ExecutionStatus.FAILED,
                target_window=label,
                error_message=str(exc),
            )

    def _press_console_key(self) -> None:
        if self.config.use_scan_code:
            _tap_scancode(int(self.config.console_scan_code), hold_s=0.045)
        else:
            _tap_vk(int(self.config.console_key_vk), hold_s=0.045)
