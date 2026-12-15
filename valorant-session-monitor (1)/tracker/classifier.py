"""Game-state classification from OCR readings. Uncertain input gives UNKNOWN."""
from tracker.models import State

MIN_CONF = 0.6
HUD_STATES = {State.UNKNOWN, State.BUY_PHASE, State.ACTIVE_ROUND, State.ROUND_END, State.OVERTIME}
IN_MATCH = {State.LOADING, State.MATCH_FOUND, State.BUY_PHASE, State.ACTIVE_ROUND,
            State.ROUND_END, State.OVERTIME}


def classify(readings):
    def ok(name, *words):
        return (name in readings and readings[name].conf >= MIN_CONF
                and any(word in readings[name].value for word in words))

    def confidence(*names):
        return min((readings[name].conf for name in names if name in readings), default=0.0)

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
            return state, confidence(name)

    # FIND MATCH is the distinctive bottom-center lobby CTA in the supplied
    # PC screenshot. Requiring an unrelated top navigation label caused
    # valid lobby screenshots to fall through to UNKNOWN.
    if ok("button", "FIND MATCH"):
        return State.LOBBY, confidence("button")

    if ok("nav", "PLAY") and ok("button", "START"):
        return State.LOBBY, confidence("nav", "button")

    if ok("nav", "STORE", "CAREER", "COLLECTION", "PROFILE", "PLAY"):
        return State.MAIN_MENU, confidence("nav")

    if (all(name in readings and readings[name].conf >= MIN_CONF
            for name in ("timer", "score_a", "score_b"))
            and ":" in readings["timer"].value
            and readings["score_a"].value.isdigit()
            and readings["score_b"].value.isdigit()):
        return State.ACTIVE_ROUND, confidence("timer", "score_a", "score_b")

    return State.UNKNOWN, 0.0
