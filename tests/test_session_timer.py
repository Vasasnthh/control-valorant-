import tempfile
import threading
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
            store.close()

    def test_background_worker_can_write_observation(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Storage(Path(folder) / "threaded.db")
            errors = []

            def worker():
                try:
                    store.observe("LOBBY", 0.95, None, None, None, None, None)
                    store.log_shutdown(123, "test", "recorded")
                except Exception as error:
                    errors.append(error)

            thread = threading.Thread(target=worker)
            thread.start()
            thread.join(timeout=5)

            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])
            store.close()


if __name__ == "__main__":
    unittest.main()
