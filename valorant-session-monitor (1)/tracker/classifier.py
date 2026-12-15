"""Game-state classification from OCR readings. Uncertain input gives UNKNOWN."""
from tracker.models import State

MIN_CONF = 0.6
HUD_STATES = {State.UNKNOWN, State.BUY_PHASE, State.ACTIVE_ROUND, State.ROUND_END, State.OVERTIME}
IN_MATCH = {State.LOADING, State.MATCH_FOUND, State.BUY_PHASE, State.ACTIVE_ROUND,
            State.ROUND_END, State.OVERTIME}


def classify(r):
    def ok(name, *words):
        return name in r and r[name].conf >= MIN_CONF and any(w in r[name].value for w in words)

    def conf(*names):
        return min((r[n].conf for n in names if n in r), default=0.0)

    rules = (
        ("banner", ("OVERTIME", "SUDDEN DEATH"), State.OVERTIME),
        ("banner", ("BUY PHASE",), State.BUY_PHASE),
        ("banner", ("ROUND WON", "ROUND LOST", "ROUND WIN", "ROUND LOSS"), State.ROUND_END),
        ("center", ("VICTORY", "DEFEAT"), State.MATCH_END),
        ("center", ("CONTINUE", "MATCH SUMMARY", "SCOREBOARD"), State.POST_MATCH),
        ("center", ("LOCK IN", "AGENT SELECT"), State.MATCH_FOUND),
        ("center", ("LOADING",), State.LOADING),
        ("button", ("CANCEL", "SEARCHING"), State.QUEUE),
    )
    for name, words, state in rules:
        if ok(name, *words):
            return state, conf(name)
    if ok("nav", "PLAY") and ok("button", "FIND MATCH", "START"):
        return State.LOBBY, conf("nav", "button")
    if ok("nav", "STORE", "CAREER", "COLLECTION", "PROFILE", "PLAY"):
        return State.MAIN_MENU, conf("nav")
    if all(k in r and r[k].conf >= MIN_CONF for k in ("timer", "score_a", "score_b")) \
            and ":" in r["timer"].value and r["score_a"].value.isdigit() and r["score_b"].value.isdigit():
        return State.ACTIVE_ROUND, conf("timer", "score_a", "score_b")
    return State.UNKNOWN, 0.0
