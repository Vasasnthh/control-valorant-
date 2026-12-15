"""Graceful close of the game window only. Never kills processes."""
import ctypes

from debug_log import event, exception
from tracker.capture import windows_for

WM_CLOSE = 0x0010


def request_close(pid, reason, storage):
    event("shutdown", "close_request_started", pid=pid, reason=reason,
          method="PostMessageW(WM_CLOSE)")
    try:
        hwnds = windows_for(pid)
        results = []
        for hwnd in hwnds:
            ok = bool(ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))
            results.append({"hwnd": int(hwnd), "post_message_succeeded": ok})

        success = any(item["post_message_succeeded"] for item in results)
        result = "close requested" if success else "no window or PostMessage failed"
        storage.log_shutdown(pid, reason, result)
        event("shutdown", "close_request_finished", pid=pid, reason=reason,
              windows=results, success=success, result=result)
        return success

    except Exception:
        exception("shutdown", "close_request_failed")
        storage.log_shutdown(pid, reason, "exception during close request")
        raise
