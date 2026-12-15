"""Endgame state machine. Shutdown requires repeated confident lobby sightings."""
from debug_log import event
from tracker.classifier import IN_MATCH
from tracker.models import State

FRESH_SECONDS = 6


class Endgame:
    def __init__(self, countdown=30, min_conf=0.8):
        self.countdown = countdown
        self.min_conf = min_conf
        self.phase = "NORMAL_MONITORING"
        self.hits = 0
        self.deadline = None
        self.queue_told = False
        self.last_ok = (None, 0.0)
        self.closed_at = -1e9

    def update(self, state, confidence, now, p50=None):
        old_phase = self.phase
        old_deadline = self.deadline
        actions = []

        if confidence < self.min_conf or state == State.UNKNOWN:
            self.hits = 0
            if self.deadline is None:
                self.phase = "UNKNOWN_RETRY"
        else:
            self.last_ok = (state, now)

            if state in IN_MATCH:
                self.hits = 0
                self.queue_told = False
                if self.deadline is not None:
                    self.deadline = None
                    actions.append("cancel_close")
                self.phase = (
                    "OVERTIME_MONITORING" if state == State.OVERTIME else
                    "FINAL_STRETCH_MONITORING" if p50 is not None and p50 < 120 else
                    "NEAR_END_MONITORING" if p50 is not None and p50 < 300 else
                    "NORMAL_MONITORING"
                )

            elif state in (State.MATCH_END, State.POST_MATCH):
                self.hits = 0
                if self.deadline is None:
                    self.phase = "MATCH_END_VERIFY" if state == State.MATCH_END else "POST_MATCH"

            elif state in (State.LOBBY, State.QUEUE):
                self.hits += 1
                is_queue = state == State.QUEUE

                if self.hits >= 2 and self.deadline is None and now - self.closed_at > 60:
                    self.deadline = now + self.countdown
                    self.phase = "CLOSE_PENDING"
                    self.queue_told = is_queue
                    actions.append("queue_notice" if is_queue else "lobby_notice")

                elif self.hits >= 2 and is_queue and not self.queue_told:
                    self.queue_told = True
                    actions.append("queue_notice")

                elif self.deadline is None:
                    self.phase = "QUEUE_WARNING" if is_queue else "LOBBY_GRACE"

            else:
                self.hits = 0
                if self.deadline is None:
                    self.phase = "NORMAL_MONITORING"

        event("enforcement", "observation_processed", state=state.name,
              confidence=round(confidence, 4), old_phase=old_phase,
              new_phase=self.phase, lobby_or_queue_hits=self.hits,
              previous_deadline=old_deadline, deadline=self.deadline,
              actions=actions)
        if self.phase != old_phase:
            event("enforcement", "phase_transition", old=old_phase, new=self.phase)
        return actions

    def tick(self, now):
        """Return a close candidate only when the last lobby reading is fresh."""
        if self.deadline is None or now < self.deadline:
            return None

        fresh_lobby = (
            self.last_ok[0] in (State.LOBBY, State.QUEUE)
            and now - self.last_ok[1] <= FRESH_SECONDS
        )
        event("enforcement", "countdown_expired", last_state=(
            self.last_ok[0].name if self.last_ok[0] else None),
            last_observation_age=round(now - self.last_ok[1], 3),
            fresh_confirmation=fresh_lobby)
        self.deadline = None
        self.hits = 0

        if fresh_lobby:
            self.phase = "CLOSE_VERIFY"
            event("enforcement", "final_close_verification_requested")
            return "verify_close"

        self.phase = "UNKNOWN_RETRY"
        return None
