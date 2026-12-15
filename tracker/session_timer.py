"""Session timing based on the game process creation time."""
from debug_log import event


class SessionTimer:
    def __init__(self, storage):
        self.storage = storage
        self.current = None
        self.last_reminder = None
        self.touched = 0
        self.limit_active = False
        storage.close_open()
        event("timer", "initialized")

    def tick(self, game, now):
        """Update state and return True when a reminder is due."""
        if game != self.current:
            previous = self.current
            if game is None:
                self.storage.close_open()
                event("timer", "game_session_ended", previous=previous)
            else:
                event("timer", "game_session_started", pid=game[0], created_at=game[1])
            self.current, self.last_reminder, self.touched = game, None, 0
            self.limit_active = False

        if game is None:
            return False

        if now - self.touched >= 30:
            self.storage.touch(game[0], game[1], now)
            self.touched = now

        settings = self.storage.settings()
        elapsed = self.elapsed(now)
        limit_seconds = settings["limit_minutes"] * 60
        active = bool(settings["monitoring"] and elapsed >= limit_seconds)

        if active != self.limit_active:
            self.limit_active = active
            event("timer", "playtime_threshold_transition", active=active,
                  pid=game[0], elapsed_seconds=round(elapsed),
                  limit_seconds=limit_seconds,
                  notifications=bool(settings["notifications"]),
                  automatic_close=bool(settings.get("auto_close", 0)))

        if not active:
            self.last_reminder = None
            return False

        if (self.last_reminder is None
                or now - self.last_reminder >= settings["repeat_minutes"] * 60):
            self.last_reminder = now
            event("timer", "reminder_due", pid=game[0],
                  notifications=bool(settings["notifications"]))
            return bool(settings["notifications"])

        return False

    def elapsed(self, now):
        return max(0, now - self.current[1]) if self.current else 0
