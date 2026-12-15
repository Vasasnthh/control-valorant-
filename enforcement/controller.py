"""Ties capture, OCR, classification, prediction and enforcement together."""
import threading
import time

from debug_log import event, exception
from enforcement import shutdown
from enforcement.state_machine import Endgame
from notifications.messages import LOBBY_MESSAGE, QUEUE_MESSAGE
from prediction.duration_model import DurationModel
from prediction.estimator import RULES, estimate, interval_for
from tracker import capture, ocr
from tracker.classifier import HUD_STATES, classify
from tracker.models import State
from vanguard_diagnostics import snapshot as vanguard_snapshot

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
        self.last_vanguard_check = 0.0
        self.vanguard_error_active = False
        self.last_state = None
        self.status = {key: "-" for key in KEYS}
        self.dur = DurationModel(storage.settings())
        self.reset()
        event("controller", "initialized", initial_settings=storage.settings())

    def reset(self):
        self.machine = Endgame()
        self.score = None
        self.mode = "DEFAULT"
        self.next_at = 0
        self.last_row = None
        self.close_verify_pending = False
        self.last_state = None
        self.vanguard_error_active = False

    def drain(self):
        with self.lock:
            out, self.events = self.events, []
        return out

    def _vanguard_snapshot_async(self, reason):
        threading.Thread(target=vanguard_snapshot, args=(reason,),
                         daemon=True, name="VanguardStatus").start()

    def step(self, game, now, settings, active):
        if game != self.session:
            previous = self.session
            self.session = game
            self.verified = None
            self.tries = 0
            self.monitoring_active = False
            self.force_capture_after_worker = False
            self.last_vanguard_check = now
            with self.lock:
                self.reset()
            event("controller", "game_session_changed", previous=previous, current=game)
            self._vanguard_snapshot_async(
                "valorant_process_started" if game else "valorant_process_exited"
            )

        if game is None:
            self.monitoring_active = False
            self.status["Enforcement"] = "Idle"
            self.status["OCR status"] = "Waiting for VALORANT"
            return

        if now - self.last_vanguard_check >= 60:
            self.last_vanguard_check = now
            self._vanguard_snapshot_async("periodic_while_valorant_running")

        if active != self.monitoring_active:
            previous_active = self.monitoring_active
            self.monitoring_active = active
            self.next_at = 0
            event("controller", "monitoring_threshold_changed",
                  was_active=previous_active, active=active,
                  pid=game[0], elapsed_seconds=round(now - game[1]),
                  configured_limit_seconds=settings["limit_minutes"] * 60)
            if not active:
                with self.lock:
                    self.machine = Endgame()
                    self.close_verify_pending = False
            elif self.busy:
                self.force_capture_after_worker = True
                event("controller", "inflight_capture_will_be_repeated",
                      reason="playtime_limit_activated_during_capture")

        with self.lock:
            self.machine.countdown = settings["countdown_seconds"]
            due = self.machine.tick(now)

        if due == "verify_close":
            event("controller", "lobby_countdown_due",
                  pid=game[0], auto_close=bool(settings["auto_close"]))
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
            event("controller", "final_verification_worker_started", pid=game[0])
            threading.Thread(target=self.verify_close, args=(game,), daemon=True,
                             name="FinalCloseVerification").start()
            return

        want = active or (self.verified is None and self.tries < 12)
        if want and now >= self.next_at and not self.busy:
            self.busy = True
            self.status["OCR status"] = "Capturing and reading screen"
            event("controller", "observation_worker_started", pid=game[0],
                  monitoring_active=active, attempt=self.tries + 1)
            threading.Thread(target=self.work, args=(game, settings), daemon=True,
                             name="GameScreenObserver").start()

    def hud(self, readings):
        a = ocr.number(readings.get("score_a"))
        b = ocr.number(readings.get("score_b"))
        if a is not None and b is not None and a >= 0 and b >= 0:
            old = self.score
            if old is None or (a >= old[0] and b >= old[1]):
                if old != (a, b):
                    event("controller", "score_updated", previous=old, current=(a, b))
                self.score = (a, b)
            else:
                event("controller", "score_regression_rejected", level=30,
                      previous=old, detected=(a, b))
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
        capture_started = time.time()
        try:
            self.tries += 1
            event("controller", "capture_cycle_started", pid=game[0],
                  attempt=self.tries, monitoring_active=self.monitoring_active)
            frame = capture.grab(game[0])
            captured_at = time.time()

            if game != self.session:
                event("controller", "stale_capture_discarded", level=30,
                      captured_game=game, current_game=self.session)
                return

            if frame is None:
                self.status["Last capture"] = time.strftime(
                    "%H:%M:%S", time.localtime(captured_at)
                )
                self.status["OCR status"] = "No frame (minimized, black or unavailable)"
                self.next_at = captured_at + 5
                event("controller", "capture_cycle_no_frame", pid=game[0])
                return

            readings, state, confidence, seconds, health, credits = self._read_state(frame)
            if game != self.session:
                event("controller", "stale_ocr_result_discarded", level=30,
                      captured_game=game, current_game=self.session)
                return

            if self.verified is None and state != State.UNKNOWN:
                self.verified = True
                event("controller", "launch_screen_verified", state=state.name,
                      confidence=round(confidence, 4))

            if state == State.VANGUARD_ERROR:
                if not self.vanguard_error_active:
                    self.vanguard_error_active = True
                    event("vanguard", "vanguard_error_state_observed", level=40,
                          pid=game[0], ocr_confidence=round(confidence, 4))
                    self._vanguard_snapshot_async("van128_screen_observed")
            else:
                self.vanguard_error_active = False

            if state != self.last_state:
                event("controller", "classified_state_changed",
                      previous=self.last_state.name if self.last_state else None,
                      current=state.name, confidence=round(confidence, 4))
                self.last_state = state

            if state == State.LOBBY:
                mode_reading = ocr.read(frame, "mode")
                mode_text = mode_reading.value if mode_reading.conf >= ocr.MIN_CONF else ""
                detected_mode = next((key for key in RULES if key in mode_text), self.mode)
                if detected_mode != self.mode:
                    event("controller", "game_mode_changed",
                          previous=self.mode, current=detected_mode, ocr=mode_text)
                self.mode = detected_mode

            if state in (State.LOBBY, State.QUEUE, State.LOADING, State.MATCH_FOUND):
                if self.score is not None:
                    event("controller", "score_cleared_for_new_or_non_match_state",
                          previous=self.score, state=state.name)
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
                            event("controller", "lobby_close_countdown_cancelled",
                                  reason="match/loading state observed", pid=game[0])
                            continue
                        message = QUEUE_MESSAGE if action == "queue_notice" else LOBBY_MESSAGE
                        self.events.append(message.format(n=settings["countdown_seconds"]))
                        event("controller", "enforcement_notification_queued",
                              action=action, state=state.name)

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

            event("controller", "capture_cycle_finished", pid=game[0],
                  state=state.name, confidence=round(confidence, 4),
                  interval_seconds=interval,
                  duration_ms=round((completed_at - capture_started) * 1000, 2),
                  next_capture_at=self.next_at)

        except Exception:
            exception("controller", "capture_cycle_failed")
            self.status["OCR status"] = "Error — see debug log"
            self.status["Enforcement"] = "Error"
            self.next_at = time.time() + 5
        finally:
            if self.force_capture_after_worker and self.monitoring_active:
                self.force_capture_after_worker = False
                self.next_at = 0
                event("controller", "immediate_recapture_forced",
                      reason="monitoring activated while prior capture was running")
            self.busy = False

    def verify_close(self, game):
        try:
            frame = capture.grab(game[0])
            if game != self.session:
                event("controller", "final_check_discarded_stale_process",
                      level=30, pid=game[0], current_game=self.session)
                return
            if frame is None:
                self.status["OCR status"] = "Final check failed: no frame"
                with self.lock:
                    self.machine.phase = "UNKNOWN_RETRY"
                self.next_at = time.time() + 3
                event("controller", "final_close_check_no_frame", level=30, pid=game[0])
                return

            readings = {name: ocr.read(frame, name)
                        for name in ("nav", "button", "banner", "center")}
            state, confidence = classify(readings)
            now = time.time()
            self.status["Last capture"] = time.strftime("%H:%M:%S", time.localtime(now))
            self.status["OCR status"] = f"Final check: {state.name} · {confidence:.0%}"
            event("controller", "final_close_state_check", pid=game[0],
                  state=state.name, confidence=round(confidence, 4))

            if state in (State.LOBBY, State.QUEUE) and confidence >= self.machine.min_conf:
                vanguard_snapshot("immediately_before_monitor_close_request")
                reason = f"final verified {state.name.lower()}"
                event("controller", "monitor_requesting_game_window_close",
                      level=30, pid=game[0], reason=reason)
                requested = shutdown.request_close(game[0], reason, self.storage)
                with self.lock:
                    self.machine.phase = "CLOSED" if requested else "CLOSE_FAILED"
                    self.machine.closed_at = now
                    phase = self.machine.phase
                self.status["Enforcement"] = phase
                event("controller", "monitor_close_request_result",
                      pid=game[0], result=phase)
                return

            if state == State.VANGUARD_ERROR:
                self._vanguard_snapshot_async("van128_during_final_close_check")

            with self.lock:
                self.machine.update(state, confidence, now)
                phase = self.machine.phase
            self.status["Enforcement"] = phase
            self.next_at = now + 3
            event("controller", "close_request_aborted",
                  reason="final screenshot did not confirm lobby/queue",
                  state=state.name, confidence=round(confidence, 4))

        except Exception:
            exception("controller", "final_close_verification_failed")
            self.status["OCR status"] = "Final check error — see debug log"
            self.status["Enforcement"] = "UNKNOWN_RETRY"
            with self.lock:
                self.machine.phase = "UNKNOWN_RETRY"
            self.next_at = time.time() + 3
        finally:
            self.busy = False
