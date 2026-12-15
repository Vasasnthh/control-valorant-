"""Match-completion estimates by score-progression simulation."""
import random

from tracker.models import State


class Rule:
    def __init__(self, target, overtime):
        self.target, self.overtime = target, overtime

    def done(self, a, b):
        if not self.overtime:
            return max(a, b) >= self.target

        if min(a, b) < self.target - 1:
            return max(a, b) >= self.target
        return abs(a - b) >= 2


RULES = {"COMPETITIVE": Rule(13, True), "UNRATED": Rule(13, False),
         "SWIFTPLAY": Rule(5, False), "SPIKE RUSH": Rule(4, False),
         "DEFAULT": Rule(13, False)}


def first_round(state, timer, mode, duration_model, rng):
    transition = duration_model.draw("transition", mode, rng)
    if state == State.BUY_PHASE:
        return (timer or duration_model.base["buy"]) + duration_model.draw(
            "active", mode, rng
        ) + transition
    if state in (State.ACTIVE_ROUND, State.OVERTIME) and timer is not None:
        return timer + transition
    if state == State.ROUND_END:
        return transition
    return sum(duration_model.draw(kind, mode, rng)
               for kind in ("buy", "active", "transition"))


def estimate(mode, a, b, state, timer, confidence, duration_model, runs=300):
    rule = RULES.get(mode, RULES["DEFAULT"])

    # If the scoreboard already satisfies the mode's terminal condition,
    # the model must not simulate an extra round.
    if rule.done(a, b):
        return {"p10": 0, "p50": 0, "p90": 0, "ot": 0.0,
                "confidence": confidence, "level": "high" if confidence >= 0.8 else "medium"}

    rng = random.Random()
    totals, overtime = [], 0

    for _ in range(runs):
        remaining = first_round(state, timer, mode, duration_model, rng)
        if rng.random() < 0.5:
            x, y = a + 1, b
        else:
            x, y = a, b + 1

        entered_overtime = rule.overtime and min(x, y) >= rule.target - 1
        while not rule.done(x, y):
            remaining += sum(
                duration_model.draw(kind, mode, rng)
                for kind in ("buy", "active", "transition")
            )
            if rng.random() < 0.5:
                x += 1
            else:
                y += 1
            entered_overtime = entered_overtime or (
                rule.overtime and min(x, y) >= rule.target - 1
            )

        totals.append(remaining)
        overtime += bool(entered_overtime)

    totals.sort()
    score_confidence = confidence * (0.6 if mode == "DEFAULT" else 1.0)
    return {
        "p10": int(totals[runs // 10]),
        "p50": int(totals[runs // 2]),
        "p90": int(totals[runs * 9 // 10]),
        "ot": overtime / runs,
        "confidence": score_confidence,
        "level": "high" if score_confidence >= 0.8 else
                 "medium" if score_confidence >= 0.6 else "low"
    }


def interval_for(state, score, rule, estimate_result, settings):
    if state in (State.LOBBY, State.QUEUE, State.MATCH_FOUND,
                 State.LOADING, State.MATCH_END, State.POST_MATCH):
        return settings["iv_verify"]
    if state in (State.UNKNOWN, State.OVERTIME):
        return settings["iv_final"]
    if not score:
        return settings["iv_near"]

    rounds_left = rule.target - max(score)
    base = (settings["iv_final"] if rounds_left <= 1 else
            settings["iv_near"] if rounds_left <= 3 else
            settings["iv_normal"])
    if estimate_result:
        if estimate_result["p50"] < 90:
            base = min(base, settings["iv_final"])
        elif estimate_result["p50"] < 300:
            base = min(base, settings["iv_near"])
    return base
