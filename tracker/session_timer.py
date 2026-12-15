"""Session timing based on the game process creation time."""


class SessionTimer:
    def __init__(self, storage):
        self.storage, self.current, self.last_reminder, self.touched = storage, None, None, 0
        storage.close_open()

    def tick(self, game, now):
        """Update state and return True when a reminder is due."""
        if game != self.current:
            if game is None:
                self.storage.close_open()
            self.current, self.last_reminder, self.touched = game, None, 0
        if game is None:
            return False
        if now - self.touched >= 30:
            self.storage.touch(game[0], game[1], now)
            self.touched = now
        settings = self.storage.settings()
        if not settings["monitoring"] or self.elapsed(now) < settings["limit_minutes"] * 60:
            self.last_reminder = None
            return False
        if self.last_reminder is None or now - self.last_reminder >= settings["repeat_minutes"] * 60:
            self.last_reminder = now
            return bool(settings["notifications"])
        return False

    def elapsed(self, now):
        return max(0, now - self.current[1]) if self.current else 0
