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
        "Last capture", "OCR status", "Enforcement")


class Controller:
    def __init__(self, storage):
        self.storage = storage
        self.lock = threading.Lock()
        self.events = []
        self.busy = False
        self.session = None
        self.verified = None
        self.tries = 0
        self.monitoring_active = False
        self.force_capture_after_worker = False
        self.close_verify_pending = False
        self.status = {key: "-" for key in KEYS}
        self.dur = DurationModel(storage.settings())
        self.reset()

    def reset(self):
        self.machine = Endgame()
        self.score = None
        self.mode = "DEFAULT"
        self.next_at = 0
        self.last_row = None
        self.close_verify_pending = False

    def drain(self):
        with self.lock:
            out, self.events = self.events, []
        return out

    def step(self, game, now, settings, active):
        if game != self.session:
            self.session = game
            self.verified = None
            self.tries = 0
            self.monitoring_active = False
            self.force_capture_after_worker = False
            with self.lock:
                self.reset()

        if game is None:
            self.monitoring_active = False
            self.status["Enforcement"] = "Idle"
            self.status["OCR status"] = "Waiting for VALORANT"
            return

        if active != self.monitoring_active:
            self.monitoring_active = active
            self.next_at = 0
            if not active:
                with self.lock:
                    self.machine = Endgame()
                    self.close_verify_pending = False
            elif self.busy:
                # An earlier launch-verification screenshot may already be
                # running. Its result predates activation, so force a fresh
                # capture as soon as that worker finishes.
                self.force_capture_after_worker = True

        with self.lock:
            self.machine.countdown = settings["countdown_seconds"]
            due = self.machine.tick(now)

        if due == "verify_close":
            if settings["auto_close"]:
                self.close_verify_pending = True
                with self.lock:
                    self.machine.phase = "CLOSE_VERIFY"
                self.status["Enforcement"] = "Final close verification"
            else:
                self.storage.log_shutdown(game[0], "lobby countdown expired",
                                          "automatic closing disabled")
                with self.lock:
                    self.machine.phase = "REMINDER_ONLY"
                    self.machine.closed_at = now

        if self.close_verify_pending and not self.busy:
            self.close_verify_pending = False
            self.busy = True
            self.status["OCR status"] = "Taking final confirmation screenshot"
            threading.Thread(target=self.verify_close, args=(game,), daemon=True).start()
            return

        want = active or (self.verified is None and self.tries < 12)
        if want and now >= self.next_at and not self.busy:
            self.busy = True
            self.status["OCR status"] = "Capturing and reading screen"
            threading.Thread(target=self.work, args=(game, settings), daemon=True).start()

    def hud(self, readings):
        a = ocr.number(readings.get("score_a"))
        b = ocr.number(readings.get("score_b"))
        if a is not None and b is not None and a >= 0 and b >= 0:
            old = self.score
            # Scores are monotonic across a match. A 60-second observation
            # gap can contain more than two round wins, so do not reject a
            # valid score simply because several rounds passed.
            if old is None or (a >= old[0] and b >= old[1]):
                self.score = (a, b)
        return ocr.clock(readings.get("timer"))

    def _read_state(self, frame):
        readings = {name: ocr.read(frame, name)
                    for name in ("nav", "button", "banner", "center")}
        state, confidence = classify(readings)
        health = credits = None

        if state in HUD_STATES:
            for name in ("score_a", "score_b", "timer", "health", "credits"):
                readings[name] = ocr.read(frame, name, digits=True)
            state, confidence = classify(readings)
            health = ocr.number(readings["health"])
            credits = ocr.number(readings["credits"])

        seconds = self.hud(readings) if state in HUD_STATES else None
        return readings, state, confidence, seconds, health, credits

    def work(self, game, settings):
        try:
            self.tries += 1
            frame = capture.grab(game[0])
            captured_at = time.time()

            # Ignore work belonging to a game process that has already exited
            # or been replaced by a new VALORANT process.
            if game != self.session:
                return

            if frame is None:
                self.status["Last capture"] = time.strftime("%H:%M:%S", time.localtime(captured_at))
                self.status["OCR status"] = "No frame (minimized, black or unavailable)"
                self.next_at = captured_at + 5
                return

            readings, state, confidence, seconds, health, credits = self._read_state(frame)
            if game != self.session:
                return

            if self.verified is None and state != State.UNKNOWN:
                self.verified = True

            if state == State.LOBBY:
                mode_reading = ocr.read(frame, "mode")
                mode_text = mode_reading.value if mode_reading.conf >= ocr.MIN_CONF else ""
                self.mode = next((key for key in RULES if key in mode_text), self.mode)

            if state in (State.LOBBY, State.QUEUE, State.LOADING, State.MATCH_FOUND):
                self.score = None

            prediction = None
            if self.score and state in HUD_STATES and state != State.UNKNOWN:
                prediction = estimate(self.mode, *self.score, state, seconds,
                                      confidence, self.dur)

            interval = interval_for(
                state, self.score, RULES.get(self.mode, RULES["DEFAULT"]),
                prediction, settings
            )

            if game != self.session:
                return

            if self.monitoring_active:
                with self.lock:
                    if game != self.session:
                        return
                    actions = self.machine.update(
                        state, confidence, time.time(),
                        prediction["p50"] if prediction else None
                    )
                    for action in actions:
                        if action == "cancel_close":
                            continue
                        message = QUEUE_MESSAGE if action == "queue_notice" else LOBBY_MESSAGE
                        self.events.append(message.format(n=settings["countdown_seconds"]))

            row = (state.name, self.score)
            if row != self.last_row:
                self.last_row = row
                self.storage.observe(state.name, confidence, self.score, seconds,
                                     health, credits, prediction and prediction["p50"])

            minutes = lambda value: f"{value // 60}m"
            read_label = f"{state.name} · {confidence:.0%}"
            if state == State.UNKNOWN:
                read_label = f"Unclassified · {confidence:.0%}"
            elif state in (State.LOBBY, State.QUEUE) and confidence < self.machine.min_conf:
                read_label += " · below close threshold"

            self.status.update({
                "Match state": state.name,
                "Score": "-" if not self.score else f"{self.score[0]} - {self.score[1]}",
                "Round timer": "-" if seconds is None else f"{seconds // 60}:{seconds % 60:02}",
                "Interval": f"{interval}s",
                "Estimate": "-" if not prediction else
                    f"{minutes(prediction['p10'])} to {minutes(prediction['p90'])} "
                    f"(P50 {minutes(prediction['p50'])})",
                "Confidence": "-" if not prediction else
                    f"{prediction['confidence']:.0%} {prediction['level']}, "
                    f"OT {prediction['ot']:.0%}",
                "Last capture": time.strftime("%H:%M:%S", time.localtime(captured_at)),
                "OCR status": read_label,
                "Enforcement": self.machine.phase if self.monitoring_active else
                    ("Before limit" if self.verified else "Verifying launch")
            })

            completed_at = time.time()
            if self.monitoring_active:
                self.next_at = completed_at + interval
            elif self.verified is None and self.tries < 12:
                self.next_at = completed_at + 5
            else:
                self.next_at = completed_at + 3600

        except Exception as error:
            self.status["OCR status"] = f"Error: {error}"
            self.status["Enforcement"] = f"Error: {error}"
            self.next_at = time.time() + 5
        finally:
            # Apply this even after an early return or capture exception.
            # The completed screenshot may have started before the limit.
            if self.force_capture_after_worker and self.monitoring_active:
                self.force_capture_after_worker = False
                self.next_at = 0
            self.busy = False

    def verify_close(self, game):
        try:
            frame = capture.grab(game[0])
            if game != self.session:
                return
            if frame is None:
                self.status["OCR status"] = "Final check failed: no frame"
                with self.lock:
                    self.machine.phase = "UNKNOWN_RETRY"
                self.next_at = time.time() + 3
                return

            readings = {name: ocr.read(frame, name)
                        for name in ("nav", "button", "banner", "center")}
            state, confidence = classify(readings)
            now = time.time()
            self.status["Last capture"] = time.strftime("%H:%M:%S", time.localtime(now))
            self.status["OCR status"] = f"Final check: {state.name} · {confidence:.0%}"

            if state in (State.LOBBY, State.QUEUE) and confidence >= self.machine.min_conf:
                reason = f"final verified {state.name.lower()}"
                requested = shutdown.request_close(game[0], reason, self.storage)
                with self.lock:
                    self.machine.phase = "CLOSED" if requested else "CLOSE_FAILED"
                    self.machine.closed_at = now
                    phase = self.machine.phase
                self.status["Enforcement"] = phase
                return

            with self.lock:
                self.machine.update(state, confidence, now)
                phase = self.machine.phase
            self.status["Enforcement"] = phase
            self.next_at = now + 3

        except Exception as error:
            self.status["OCR status"] = f"Final check error: {error}"
            self.status["Enforcement"] = "UNKNOWN_RETRY"
            with self.lock:
                self.machine.phase = "UNKNOWN_RETRY"
            self.next_at = time.time() + 3
        finally:
            self.busy = False
