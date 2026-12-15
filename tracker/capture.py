"""Capture only the VALORANT client area."""
import ctypes
import ctypes.wintypes as wt

import mss
import numpy as np

from debug_log import event, exception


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
    event("capture", "windows_enumerated", pid=pid, count=len(found),
          handles=[int(hwnd) for hwnd in found])
    return found


def client_box(hwnd):
    user32, rect, origin = ctypes.windll.user32, wt.RECT(), wt.POINT(0, 0)
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        event("capture", "get_client_rect_failed", level=30, hwnd=int(hwnd))
        return {"left": 0, "top": 0, "width": 0, "height": 0}
    if not user32.ClientToScreen(hwnd, ctypes.byref(origin)):
        event("capture", "client_to_screen_failed", level=30, hwnd=int(hwnd))
        return {"left": 0, "top": 0, "width": 0, "height": 0}
    box = {"left": origin.x, "top": origin.y,
           "width": rect.right, "height": rect.bottom}
    event("capture", "client_box", hwnd=int(hwnd), **box)
    return box


def grab(pid):
    """Return a BGRA frame, or None when minimized, missing or black."""
    try:
        handles = windows_for(pid)
        active_handles = [hwnd for hwnd in handles
                          if not ctypes.windll.user32.IsIconic(hwnd)]
        minimized = len(handles) - len(active_handles)
        boxes = [client_box(hwnd) for hwnd in active_handles]
        boxes = [box for box in boxes if box["width"] > 300 and box["height"] > 300]

        if not boxes:
            event("capture", "no_usable_game_window", level=30, pid=pid,
                  visible_windows=len(handles), minimized_windows=minimized)
            return None

        box = max(boxes, key=lambda item: item["width"] * item["height"])
        with mss.mss() as sct:
            frame = np.array(sct.grab(box))

        mean_value = float(frame.mean())
        details = {
            "pid": pid,
            "shape": list(frame.shape),
            "mean_pixel_value": round(mean_value, 3),
            "minimized_windows": minimized,
            "capture_box": box
        }
        if mean_value < 2:
            event("capture", "black_frame", level=30, **details)
            return None

        event("capture", "frame_captured", **details)
        return frame

    except Exception:
        exception("capture", "frame_capture_failed")
        raise
