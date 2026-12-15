"""Thread-safe SQLite storage for settings and session history."""
import os
import sqlite3
import threading
from pathlib import Path

from debug_log import event, exception

DEFAULTS = {"limit_minutes": 240, "monitoring": 1, "notifications": 1,
            "sound": 1, "repeat_minutes": 15, "auto_close": 1,
            "countdown_seconds": 30, "startup": 0, "iv_normal": 60, "iv_near": 15,
            "iv_final": 5, "iv_verify": 3}


def default_path():
    root = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    return root / "ValorantSessionMonitor" / "data.db"


class Storage:
    def __init__(self, path=None):
        path = Path(path or default_path())
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        with self.lock, self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value INTEGER)")
            self.db.execute("CREATE TABLE IF NOT EXISTS sessions(pid INTEGER, started REAL, "
                            "last_seen REAL, ended REAL, PRIMARY KEY(pid, started))")
        self._extra()
        event("database", "opened", database_path=str(path),
              cross_thread_access=True)

    def _extra(self):
        with self.lock, self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS observations(ts REAL, state TEXT, conf REAL, "
                            "score TEXT, timer INTEGER, health INTEGER, credits INTEGER, p50 INTEGER)")
            self.db.execute("CREATE TABLE IF NOT EXISTS shutdowns(ts REAL, pid INTEGER, reason TEXT, result TEXT)")

    def observe(self, state, conf, score, timer, health, credits, p50):
        try:
            with self.lock, self.db:
                self.db.execute("INSERT INTO observations VALUES(strftime('%s','now'), ?, ?, ?, ?, ?, ?, ?)",
                                (state, conf, score and f"{score[0]}-{score[1]}",
                                 timer, health, credits, p50))
            event("database", "observation_saved", state=state, confidence=round(conf, 4),
                  score=score, round_timer=timer, health=health, credits=credits,
                  predicted_p50=p50)
        except Exception:
            exception("database", "observation_save_failed")
            raise

    def log_shutdown(self, pid, reason, result):
        with self.lock, self.db:
            self.db.execute("INSERT INTO shutdowns VALUES(strftime('%s','now'), ?, ?, ?)",
                            (pid, reason, result))
        event("database", "shutdown_record_saved", pid=pid, reason=reason, result=result)

    def settings(self):
        with self.lock:
            return {**DEFAULTS, **dict(self.db.execute("SELECT key, value FROM settings"))}

    def save(self, values):
        with self.lock, self.db:
            self.db.executemany("REPLACE INTO settings VALUES(?, ?)", values.items())
        event("database", "settings_saved", **values)

    def touch(self, pid, started, now):
        """Record that a game process is running and close any other open session."""
        with self.lock, self.db:
            self.db.execute("UPDATE sessions SET ended=last_seen WHERE ended IS NULL "
                            "AND NOT (pid=? AND started=?)", (pid, started))
            self.db.execute("INSERT OR IGNORE INTO sessions VALUES(?, ?, ?, NULL)",
                            (pid, started, now))
            self.db.execute("UPDATE sessions SET last_seen=?, ended=NULL WHERE pid=? AND started=?",
                            (now, pid, started))
        event("database", "session_touched", pid=pid, process_created_at=started)

    def close_open(self):
        with self.lock, self.db:
            cursor = self.db.execute(
                "UPDATE sessions SET ended=last_seen WHERE ended IS NULL"
            )
            changed = cursor.rowcount
        if changed:
            event("database", "open_sessions_closed", count=changed)

    def history(self, count=50):
        with self.lock:
            return self.db.execute(
                "SELECT started, COALESCE(ended, last_seen), ended FROM sessions "
                "ORDER BY started DESC LIMIT ?", (count,)
            ).fetchall()

    def close(self):
        with self.lock:
            self.db.close()
        event("database", "closed")
