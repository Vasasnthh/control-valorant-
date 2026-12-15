"""Find the real game process. Riot Client is deliberately ignored."""
import psutil

from debug_log import event, exception

GAME = "valorant-win64-shipping.exe"
RIOT_CLIENT = "riotclientservices.exe"


def find_game():
    """Return (pid, creation time) of the oldest game process, or None."""
    found = []
    observed_names = set()

    try:
        for proc in psutil.process_iter(["pid", "name", "create_time"]):
            try:
                info = proc.info
                name = (info.get("name") or "").lower()
                if name in (GAME, RIOT_CLIENT):
                    observed_names.add(name)
                if name == GAME and info.get("create_time"):
                    found.append((info["create_time"], info["pid"]))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        if not found:
            event("process", "scan_complete", game_found=False,
                  riot_client_seen=RIOT_CLIENT in observed_names,
                  relevant_processes=sorted(observed_names))
            return None

        started, pid = min(found)
        result = (pid, started)
        event("process", "valorant_detected", pid=pid, created_at=started,
              candidate_count=len(found),
              riot_client_seen=RIOT_CLIENT in observed_names)
        return result

    except Exception:
        exception("process", "scan_failed")
        raise
