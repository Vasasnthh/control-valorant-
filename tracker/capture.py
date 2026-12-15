"""Capture only the VALORANT client area."""
import ctypes
import ctypes.wintypes as wt

import mss
import numpy as np


def windows_for(pid):
    user32, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def visit(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    return found


def client_box(hwnd):
    user32, rect, origin = ctypes.windll.user32, wt.RECT(), wt.POINT(0, 0)
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    return {"left": origin.x, "top": origin.y, "width": rect.right, "height": rect.bottom}


def grab(pid):
    """Return a BGRA frame, or None when minimized, missing or black."""
    boxes = [client_box(h) for h in windows_for(pid) if not ctypes.windll.user32.IsIconic(h)]
    boxes = [b for b in boxes if b["width"] > 300 and b["height"] > 300]
    if not boxes:
        return None
    with mss.mss() as sct:
        frame = np.array(sct.grab(max(boxes, key=lambda b: b["width"] * b["height"])))
    return None if frame.mean() < 2 else frame
