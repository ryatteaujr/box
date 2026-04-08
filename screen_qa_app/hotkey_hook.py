from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Callable


WM_HOTKEY = 0x0312
WM_QUIT = 0x0012


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class HotkeyHook:
    def __init__(self, hotkey_id: int, virtual_key: int, on_trigger: Callable[[], None]) -> None:
        self.hotkey_id = hotkey_id
        self.virtual_key = virtual_key
        self.on_trigger = on_trigger
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._registered = False

    def start(self) -> None:
        if self.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="BoxHotkeyListener", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self._thread = None

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _run(self) -> None:
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, self.hotkey_id, 0, self.virtual_key):
            raise ctypes.WinError()
        self._registered = True

        msg = MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
                    self.on_trigger()
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self._registered:
                user32.UnregisterHotKey(None, self.hotkey_id)
                self._registered = False
            self._thread_id = 0
