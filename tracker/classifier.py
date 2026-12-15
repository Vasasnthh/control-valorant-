"""Game-state classification from OCR readings. Uncertain input gives UNKNOWN."""
from debug_log import event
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
        ("center", ("VAN 128", "VANGUARD ANTI-CHEAT", "NOT BEEN INITIALIZED"),
         State.VANGUARD_ERROR),
        ("banner", ("OVERTIME", "SUDDEN DEATH"), State.OVERTIME),
        ("banner", ("BUY PHASE",), State.BUY_PHASE),
        ("banner", ("ROUND WON", "ROUND LOST", "ROUND WIN", "ROUND LOSS"), State.ROUND_END),
        ("center", ("VICTORY", "DEFEAT"), State.MATCH_END),
        ("center", ("CONTINUE", "MATCH SUMMARY", "SCOREBOARD"), State.POST_MATCH),
        ("center", ("LOCK IN", "AGENT SELECT"), State.MATCH_FOUND),
        ("center", ("LOADING",), State.LOADING),
        ("button", ("CANCEL", "SEARCHING"), State.QUEUE),
    )

    result = (State.UNKNOWN, 0.0)
    for name, words, state in rules:
        if ok(name, *words):
            result = (state, confidence(name))
            break

    if result[0] == State.UNKNOWN and ok("button", "FIND MATCH"):
        result = (State.LOBBY, confidence("button"))

    if result[0] == State.UNKNOWN and ok("nav", "PLAY") and ok("button", "START"):
        result = (State.LOBBY, confidence("nav", "button"))

    if result[0] == State.UNKNOWN and ok(
        "nav", "STORE", "CAREER", "COLLECTION", "PROFILE", "PLAY"
    ):
        result = (State.MAIN_MENU, confidence("nav"))

    if result[0] == State.UNKNOWN and (
        all(name in readings and readings[name].conf >= MIN_CONF
            for name in ("timer", "score_a", "score_b"))
        and ":" in readings["timer"].value
        and readings["score_a"].value.isdigit()
        and readings["score_b"].value.isdigit()
    ):
        result = (State.ACTIVE_ROUND, confidence("timer", "score_a", "score_b"))

    event(
        "classifier", "state_classified",
        state=result[0].name, confidence=round(result[1], 4),
        readings={name: {"value": reading.value, "confidence": round(reading.conf, 4)}
                  for name, reading in readings.items()}
    )
    if result[0] == State.VANGUARD_ERROR:
        event("vanguard", "error_screen_detected", level=40,
              evidence=readings.get("center").value if readings.get("center") else "")
    return result
