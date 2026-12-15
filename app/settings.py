"""Windows startup registration."""
import sys
from pathlib import Path

from debug_log import event, exception

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_startup(enabled):
    import winreg

    if getattr(sys, "frozen", False):
        command = f'"{sys.executable}"'
    else:
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        command = f'"{pythonw}" "{Path(__file__).resolve().parents[1] / "main.py"}"'

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0,
                            winreg.KEY_SET_VALUE) as registry_key:
            if enabled:
                winreg.SetValueEx(registry_key, "ValorantSessionMonitor", 0,
                                  winreg.REG_SZ, command)
                event("windows", "startup_registration_enabled", command=command)
            else:
                try:
                    winreg.DeleteValue(registry_key, "ValorantSessionMonitor")
                    event("windows", "startup_registration_removed")
                except FileNotFoundError:
                    event("windows", "startup_registration_already_absent")
    except Exception:
        exception("windows", "startup_registration_failed")
        raise
