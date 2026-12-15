"""VALORANT Session Monitor entry point."""
import ctypes
import socket
import tkinter as tk

from app.dashboard import Dashboard
from database.storage import Storage


def main():
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 47653))
    except OSError:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    root = tk.Tk()
    Dashboard(root, Storage())
    root.mainloop()
    lock.close()


if __name__ == "__main__":
    main()
