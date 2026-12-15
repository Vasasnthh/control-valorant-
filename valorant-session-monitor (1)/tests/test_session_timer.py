import tempfile
import unittest
from pathlib import Path

from database.storage import Storage
from tracker.session_timer import SessionTimer


class TimerTests(unittest.TestCase):
    def test_limit_edits_keep_start_time(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Storage(Path(folder) / "t.db")
            timer = SessionTimer(store)
            game = (1, 1000.0)
            self.assertFalse(timer.tick(game, 1000 + 3600))
            store.save({"limit_minutes": 30})
            self.assertTrue(timer.tick(game, 1000 + 3605))
            self.assertFalse(timer.tick(game, 1000 + 3610))
            store.save({"limit_minutes": 120})
            self.assertFalse(timer.tick(game, 1000 + 3615))
            self.assertEqual(timer.elapsed(1000 + 3615), 3615)
            timer.tick(None, 5000)
            self.assertEqual(len(store.history()), 1)
            store.db.close()


if __name__ == "__main__":
    unittest.main()
