import unittest

from enforcement.state_machine import Endgame
from prediction.duration_model import DurationModel
from prediction.estimator import RULES, estimate
from tracker.classifier import classify
from tracker.models import Reading, State


def rd(text, conf=0.95):
    return Reading(text, conf, "x", 0.0)


class LogicTests(unittest.TestCase):
    def test_rules_and_estimate(self):
        self.assertTrue(RULES["SPIKE RUSH"].done(4, 2))
        self.assertFalse(RULES["COMPETITIVE"].done(13, 12))
        est = estimate("COMPETITIVE", 12, 11, State.BUY_PHASE, 30, 0.9, DurationModel())
        self.assertTrue(est["p10"] <= est["p50"] <= est["p90"])
        self.assertGreater(est["ot"], 0.2)

    def test_classifier(self):
        self.assertEqual(classify({"nav": rd("PLAY"), "button": rd("FIND MATCH")})[0], State.LOBBY)
        self.assertEqual(classify({"banner": rd("ROUND 1 BUY PHASE")})[0], State.BUY_PHASE)
        self.assertEqual(classify({"nav": rd("PLAY", 0.3), "button": rd("FIND MATCH", 0.3)})[0], State.UNKNOWN)

    def test_enforcement(self):
        m = Endgame(30)
        m.update(State.LOBBY, 0.9, 0)
        self.assertEqual(m.update(State.LOBBY, 0.9, 3), ["lobby_notice"])
        self.assertEqual(m.update(State.QUEUE, 0.9, 6), ["queue_notice"])
        self.assertEqual(m.deadline, 33)
        self.assertEqual(m.update(State.LOADING, 0.9, 9), ["cancel_close"])
        self.assertIsNone(m.tick(40))
        m.update(State.LOBBY, 0.9, 50)
        m.update(State.LOBBY, 0.9, 53)
        self.assertIsNone(m.tick(84))
        self.assertEqual(m.phase, "UNKNOWN_RETRY")
        m = Endgame(30)
        m.update(State.LOBBY, 0.9, 0)
        m.update(State.LOBBY, 0.9, 3)
        m.update(State.LOBBY, 0.9, 32)
        self.assertEqual(m.tick(34), "close")
        m = Endgame(30)
        for t in range(0, 20, 3):
            m.update(State.LOBBY, 0.5, t)
        self.assertIsNone(m.deadline)


if __name__ == "__main__":
    unittest.main()
