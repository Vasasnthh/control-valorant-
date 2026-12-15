import unittest

from enforcement.state_machine import Endgame
from prediction.duration_model import DurationModel
from prediction.estimator import RULES, estimate
from tracker.classifier import classify
from tracker.models import Reading, State


def rd(text, conf=0.95):
    return Reading(text, conf, "x", 0.0)


class LogicTests(unittest.TestCase):
    def test_competitive_regulation_and_overtime_rules(self):
        rule = RULES["COMPETITIVE"]
        self.assertTrue(rule.done(13, 11))
        self.assertFalse(rule.done(13, 12))
        self.assertTrue(rule.done(14, 12))
        self.assertFalse(rule.done(15, 15))
        self.assertFalse(rule.done(16, 16))
        self.assertTrue(rule.done(16, 14))

    def test_other_mode_rules(self):
        self.assertTrue(RULES["SPIKE RUSH"].done(4, 2))
        self.assertFalse(RULES["COMPETITIVE"].done(13, 12))

    def test_terminal_score_has_zero_remaining_estimate(self):
        result = estimate("COMPETITIVE", 13, 11, State.ACTIVE_ROUND,
                          40, 0.95, DurationModel())
        self.assertEqual((result["p10"], result["p50"], result["p90"]), (0, 0, 0))

    def test_rules_and_estimate(self):
        result = estimate("COMPETITIVE", 12, 11, State.BUY_PHASE,
                          30, 0.9, DurationModel())
        self.assertTrue(result["p10"] <= result["p50"] <= result["p90"])
        self.assertGreater(result["ot"], 0.2)

    def test_classifier(self):
        self.assertEqual(classify({"button": rd("FIND MATCH")})[0], State.LOBBY)
        self.assertEqual(classify({"button": rd("CANCEL SEARCHING")})[0], State.QUEUE)
        self.assertEqual(classify({"banner": rd("ROUND 1 BUY PHASE")})[0],
                         State.BUY_PHASE)
        self.assertEqual(classify({"nav": rd("PLAY", 0.3),
                                   "button": rd("FIND MATCH", 0.3)})[0],
                         State.UNKNOWN)

    def test_vanguard_error_screen_is_distinct(self):
        state, confidence = classify({
            "center": rd("ERROR VANGUARD ANTI-CHEAT HAS NOT BEEN INITIALIZED ERROR CODE VAN 128")
        })
        self.assertEqual(state, State.VANGUARD_ERROR)
        self.assertGreater(confidence, 0.8)

    def test_vanguard_error_never_starts_lobby_countdown(self):
        machine = Endgame(30)
        actions = machine.update(State.VANGUARD_ERROR, 0.95, 100)
        self.assertEqual(actions, [])
        self.assertIsNone(machine.deadline)
        self.assertNotEqual(machine.phase, "CLOSE_PENDING")

    def test_enforcement(self):
        machine = Endgame(30)
        machine.update(State.LOBBY, 0.9, 0)
        self.assertEqual(machine.update(State.LOBBY, 0.9, 3), ["lobby_notice"])
        self.assertEqual(machine.update(State.QUEUE, 0.9, 6), ["queue_notice"])
        self.assertEqual(machine.deadline, 33)
        self.assertEqual(machine.update(State.LOADING, 0.9, 9), ["cancel_close"])
        self.assertIsNone(machine.tick(40))

        machine = Endgame(30)
        machine.update(State.LOBBY, 0.9, 0)
        machine.update(State.LOBBY, 0.9, 3)
        self.assertIsNone(machine.tick(32))
        self.assertEqual(machine.tick(34), "verify_close")
        self.assertEqual(machine.phase, "CLOSE_VERIFY")

        machine = Endgame(30)
        machine.update(State.LOBBY, 0.9, 0)
        machine.update(State.LOBBY, 0.9, 3)
        self.assertIsNone(machine.tick(34))
        self.assertEqual(machine.phase, "UNKNOWN_RETRY")

        machine = Endgame(30)
        for timestamp in range(0, 20, 3):
            machine.update(State.LOBBY, 0.5, timestamp)
        self.assertIsNone(machine.deadline)


if __name__ == "__main__":
    unittest.main()
