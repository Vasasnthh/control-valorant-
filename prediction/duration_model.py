"""Round duration model with per-mode scaling and optional stored overrides."""
BASE = {"buy": 30, "active": 85, "transition": 8}
SCALE = {"SPIKE RUSH": 0.55, "SWIFTPLAY": 0.9}


class DurationModel:
    def __init__(self, overrides=None):
        self.base = {k: (overrides or {}).get("dur_" + k, v) for k, v in BASE.items()}

    def draw(self, kind, mode, rng):
        mean = self.base[kind] * SCALE.get(mode, 1)
        return max(3.0, rng.gauss(mean, mean * 0.25))
