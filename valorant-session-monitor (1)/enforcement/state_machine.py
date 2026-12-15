"""Endgame state machine. Pure logic: closing needs two confident lobby or queue sightings."""
from tracker.classifier import IN_MATCH
from tracker.models import State

FRESH_SECONDS = 6


class Endgame:
    def __init__(self, countdown=30, min_conf=0.8):
        self.countdown, self.min_conf = countdown, min_conf
        self.phase, self.hits, self.deadline = "NORMAL_MONITORING", 0, None
        self.queue_told, self.last_ok, self.closed_at = False, (None, 0.0), -1e9

    def update(self, state, conf, now, p50=None):
        acts = []
        if conf < self.min_conf or state == State.UNKNOWN:
            self.hits = 0
            if self.deadline is None:
                self.phase = "UNKNOWN_RETRY"
            return acts
        self.last_ok = (state, now)
        if state in IN_MATCH:
            self.hits, self.queue_told = 0, False
            if self.deadline is not None:
                self.deadline = None
                acts.append("cancel_close")
            self.phase = ("OVERTIME_MONITORING" if state == State.OVERTIME else
                          "FINAL_STRETCH_MONITORING" if p50 is not None and p50 < 120 else
                          "NEAR_END_MONITORING" if p50 is not None and p50 < 300 else "NORMAL_MONITORING")
        elif state in (State.MATCH_END, State.POST_MATCH):
            self.hits = 0
            if self.deadline is None:
                self.phase = "MATCH_END_VERIFY" if state == State.MATCH_END else "POST_MATCH"
        elif state in (State.LOBBY, State.QUEUE):
            self.hits += 1
            queue = state == State.QUEUE
            if self.hits >= 2 and self.deadline is None and now - self.closed_at > 60:
                self.deadline, self.phase, self.queue_told = now + self.countdown, "CLOSE_PENDING", queue
                acts.append("queue_notice" if queue else "lobby_notice")
            elif self.hits >= 2 and queue and not self.queue_told:
                self.queue_told = True
                acts.append("queue_notice")
            elif self.deadline is None:
                self.phase = "QUEUE_WARNING" if queue else "LOBBY_GRACE"
        else:
            self.hits = 0
            if self.deadline is None:
                self.phase = "NORMAL_MONITORING"
        return acts

    def tick(self, now):
        """Return close only if a fresh confident lobby or queue reading backs it."""
        if self.deadline is None or now < self.deadline:
            return None
        ok = self.last_ok[0] in (State.LOBBY, State.QUEUE) and now - self.last_ok[1] <= FRESH_SECONDS
        self.deadline, self.hits = None, 0
        self.phase = "CLOSED" if ok else "UNKNOWN_RETRY"
        if ok:
            self.closed_at = now
        return "close" if ok else None
