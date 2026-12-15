"""Ties capture, OCR, classification, prediction and enforcement together."""
import threading
import time

from enforcement import shutdown
from enforcement.state_machine import Endgame
from notifications.messages import LOBBY_MESSAGE, QUEUE_MESSAGE
from prediction.duration_model import DurationModel
from prediction.estimator import RULES, estimate, interval_for
from tracker import capture, ocr
from tracker.classifier import HUD_STATES, classify
from tracker.models import State

KEYS = ("Match state", "Score", "Round timer", "Interval", "Estimate", "Confidence",
        "Last capture", "Enforcement")


class Controller:
    def __init__(self, storage):
        self.storage, self.lock, self.events, self.busy = storage, threading.Lock(), [], False
        self.session, self.verified, self.tries = None, None, 0
        self.status = {k: "-" for k in KEYS}
        self.dur = DurationModel(storage.settings())
        self.reset()

    def reset(self):
        self.machine, self.score, self.mode, self.next_at, self.last_row = Endgame(), None, "DEFAULT", 0, None

    def drain(self):
        with self.lock:
            out, self.events = self.events, []
        return out

    def step(self, game, now, settings, active):
        if game != self.session:
            self.session, self.verified, self.tries = game, None, 0
            self.reset()
        if game is None:
            self.status["Enforcement"] = "Idle"
            return
        if not active:
            self.status["Enforcement"] = "Before limit" if self.verified is not None else "Verifying launch"
            if self.machine.phase != "NORMAL_MONITORING":
                self.machine = Endgame()
        self.machine.countdown = settings["countdown_seconds"]
        with self.lock:
            due = self.machine.tick(now)
        if due:
            if settings["auto_close"]:
                shutdown.request_close(game[0], "lobby countdown expired", self.storage)
            else:
                self.storage.log_shutdown(game[0], "lobby countdown expired", "auto close disabled")
        want = active or (self.verified is None and self.tries < 12)
        if want and now >= self.next_at and not self.busy:
            self.busy = True
            threading.Thread(target=self.work, args=(game, settings, active), daemon=True).start()

    def hud(self, r):
        a, b = ocr.number(r.get("score_a")), ocr.number(r.get("score_b"))
        if a is not None and b is not None:
            old = self.score
            if old is None or (a >= old[0] and b >= old[1] and a + b - sum(old) <= 2):
                self.score = (a, b)
        return ocr.clock(r.get("timer"))

    def work(self, game, settings, active):
        try:
            self.tries += 1
            frame = capture.grab(game[0])
            if frame is None:
                self.next_at = time.time() + 5
                self.status["Last capture"] = "no frame"
                return
            r = {n: ocr.read(frame, n) for n in ("nav", "button", "banner", "center")}
            state, conf = classify(r)
            health = credits = None
            if state in HUD_STATES:
                for n in ("score_a", "score_b", "timer", "health", "credits"):
                    r[n] = ocr.read(frame, n, digits=True)
                state, conf = classify(r)
                health, credits = ocr.number(r["health"]), ocr.number(r["credits"])
            if self.verified is None:
                self.verified = state != State.UNKNOWN
            if state == State.LOBBY:
                mode = ocr.read(frame, "mode").value
                self.mode = next((k for k in RULES if k in mode), self.mode)
            if state in (State.LOBBY, State.LOADING, State.MATCH_FOUND, State.QUEUE):
                self.score = None
            secs = self.hud(r) if state in HUD_STATES else None
            est = None
            if self.score and state in HUD_STATES and state != State.UNKNOWN:
                est = estimate(self.mode, *self.score, state, secs, conf, self.dur)
            interval = interval_for(state, self.score, RULES.get(self.mode, RULES["DEFAULT"]), est, settings)
            if active:
                with self.lock:
                    acts = self.machine.update(state, conf, time.time(), est["p50"] if est else None)
                    for act in acts:
                        text = QUEUE_MESSAGE if act == "queue_notice" else LOBBY_MESSAGE
                        if act != "cancel_close":
                            self.events.append(text.format(n=settings["countdown_seconds"]))
            row = (state.name, self.score)
            if row != self.last_row:
                self.last_row = row
                self.storage.observe(state.name, conf, self.score, secs, health, credits, est and est["p50"])
            minutes = lambda s: f"{s // 60}m"
            self.status.update({
                "Match state": state.name, "Score": "-" if not self.score else f"{self.score[0]} - {self.score[1]}",
                "Round timer": "-" if secs is None else f"{secs // 60}:{secs % 60:02}", "Interval": f"{interval}s",
                "Estimate": "-" if not est else f"{minutes(est['p10'])} to {minutes(est['p90'])} (P50 {minutes(est['p50'])})",
                "Confidence": f"{conf:.0%}" + (f" {est['level']}, OT {est['ot']:.0%}" if est else ""),
                "Last capture": time.strftime("%H:%M:%S"),
                "Enforcement": self.machine.phase if active else "Before limit"})
            self.next_at = time.time() + (interval if active else 3600)
        except Exception as error:
            self.status["Enforcement"] = f"Error: {error}"
            self.next_at = time.time() + 10
        finally:
            self.busy = False
