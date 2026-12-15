"""Match-completion estimates by score-progression simulation."""
import random

from tracker.models import State


class Rule:
    def __init__(self, target, overtime):
        self.target, self.overtime = target, overtime

    def done(self, a, b):
        top = max(a, b)
        if not self.overtime:
            return top >= self.target
        return (top >= self.target and abs(a - b) >= 2) or a + b >= 2 * self.target + 4


RULES = {"COMPETITIVE": Rule(13, True), "UNRATED": Rule(13, False), "SWIFTPLAY": Rule(5, False),
         "SPIKE RUSH": Rule(4, False), "DEFAULT": Rule(13, False)}


def first_round(state, timer, mode, dur, rng):
    transition = dur.draw("transition", mode, rng)
    if state == State.BUY_PHASE:
        return (timer or dur.base["buy"]) + dur.draw("active", mode, rng) + transition
    if state in (State.ACTIVE_ROUND, State.OVERTIME) and timer is not None:
        return timer + transition
    if state == State.ROUND_END:
        return transition
    return sum(dur.draw(k, mode, rng) for k in ("buy", "active", "transition"))


def estimate(mode, a, b, state, timer, conf, dur, runs=300):
    rule, rng, totals, overtime = RULES.get(mode, RULES["DEFAULT"]), random.Random(), [], 0
    for _ in range(runs):
        t = first_round(state, timer, mode, dur, rng)
        x, y = (a + 1, b) if rng.random() < 0.5 else (a, b + 1)
        went = rule.overtime and min(x, y) >= rule.target - 1
        while not rule.done(x, y):
            t += sum(dur.draw(k, mode, rng) for k in ("buy", "active", "transition"))
            x, y = (x + 1, y) if rng.random() < 0.5 else (x, y + 1)
            went = went or (rule.overtime and min(x, y) >= rule.target - 1)
        totals.append(t)
        overtime += went
    totals.sort()
    c = conf * (0.6 if mode == "DEFAULT" else 1.0)
    return {"p10": int(totals[runs // 10]), "p50": int(totals[runs // 2]), "p90": int(totals[runs * 9 // 10]),
            "ot": overtime / runs, "confidence": c, "level": "high" if c >= 0.8 else "medium" if c >= 0.6 else "low"}


def interval_for(state, score, rule, est, s):
    if state in (State.LOBBY, State.QUEUE, State.MATCH_FOUND, State.LOADING, State.MATCH_END, State.POST_MATCH):
        return s["iv_verify"]
    if state in (State.UNKNOWN, State.OVERTIME):
        return s["iv_final"]
    if not score:
        return s["iv_near"]
    left = rule.target - max(score)
    base = s["iv_final"] if left <= 1 else s["iv_near"] if left <= 3 else s["iv_normal"]
    if est:
        base = min(base, s["iv_final"] if est["p50"] < 90 else s["iv_near"] if est["p50"] < 300 else base)
    return base
