"""Windows startup registration."""
import sys
from pathlib import Path

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_startup(enabled):
    import winreg
    if getattr(sys, "frozen", False):
        command = f'"{sys.executable}"'
    else:
        command = f'"{sys.executable.replace("python.exe", "pythonw.exe")}" "{Path(__file__).resolve().parents[1] / "main.py"}"'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, "ValorantSessionMonitor", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "ValorantSessionMonitor")
            except FileNotFoundError:
                pass
