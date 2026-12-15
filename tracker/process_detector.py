"""Find the real game process. Riot Client is deliberately ignored."""
import psutil

GAME = "valorant-win64-shipping.exe"


def find_game():
    """Return (pid, creation time) of the oldest game process, or None."""
    found = []
    for proc in psutil.process_iter(["pid", "name", "create_time"]):
        info = proc.info
        if (info["name"] or "").lower() == GAME and info["create_time"]:
            found.append((info["create_time"], info["pid"]))
    if not found:
        return None
    started, pid = min(found)
    return pid, started
