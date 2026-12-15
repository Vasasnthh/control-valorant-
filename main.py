"""VALORANT Session Monitor entry point."""
import ctypes
import socket
import sys
import threading
import tkinter as tk

from app.dashboard import Dashboard
from database.storage import Storage
from debug_log import event, exception
from vanguard_diagnostics import snapshot


def _uncaught_exception(exc_type, exc_value, exc_traceback):
    event("app", "uncaught_exception", level=40,
          exception_type=getattr(exc_type, "__name__", str(exc_type)),
          message=str(exc_value))
    sys.__excepthook__(exc_type, exc_value, exc_traceback)


def _thread_exception(args):
    event("app", "uncaught_thread_exception", level=40,
          thread=getattr(args.thread, "name", "unknown"),
          exception_type=getattr(args.exc_type, "__name__", str(args.exc_type)),
          message=str(args.exc_value))
    threading.__excepthook__(args)


def main():
    sys.excepthook = _uncaught_exception
    threading.excepthook = _thread_exception
    event("app", "startup", python=sys.version.split()[0], platform=sys.platform)
    threading.Thread(target=snapshot, args=("application_start",), daemon=True,
                     name="VanguardDiagnostics").start()

    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 47653))
    except OSError as error:
        event("app", "second_instance_prevented", level=30, error=str(error))
        lock.close()
        return

    try:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception as error:
            event("app", "dpi_awareness_unavailable", level=30, error=str(error))

        root = tk.Tk()
        Dashboard(root, Storage())
        event("app", "dashboard_started")
        root.mainloop()
        event("app", "mainloop_stopped")
    except Exception:
        exception("app", "startup_or_mainloop_failed")
        raise
    finally:
        lock.close()
        event("app", "shutdown")
