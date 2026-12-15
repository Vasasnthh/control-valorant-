"""Graceful close of the game window only. Never kills processes."""
import ctypes

from tracker.capture import windows_for

WM_CLOSE = 0x0010


def request_close(pid, reason, storage):
    hwnds = windows_for(pid)
    for hwnd in hwnds:
        ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    storage.log_shutdown(pid, reason, "close requested" if hwnds else "no window found")
    return bool(hwnds)
