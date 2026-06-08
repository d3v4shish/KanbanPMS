import threading
import time
import unittest

from common.save_coordinator import SaveCoordinator


class _DummyLogger:
    def info(self, *_args, **_kwargs):
        return None

    def error(self, *_args, **_kwargs):
        return None


class _RecordingSaver:
    def __init__(self, delay=0.0):
        self.delay = float(delay)
        self.payloads = []
        self.lock = threading.Lock()

    def save(self, payload):
        if self.delay:
            time.sleep(self.delay)
        with self.lock:
            self.payloads.append(dict(payload))


class SaveCoordinatorTests(unittest.TestCase):
    def test_completion_preserves_dirty_revision(self):
        coordinator = SaveCoordinator(_DummyLogger())
        saver = _RecordingSaver()
        try:
            queued = coordinator.enqueue(
                board_id="board-1",
                payload={"board_id": "board-1", "value": "saved"},
                saver=saver,
                category="default",
                path="board-1.json",
                revision=42,
            )

            self.assertTrue(queued)
            self.assertTrue(coordinator.flush(timeout_ms=2000))
            completed, failed = coordinator.consume_results()

            self.assertFalse(failed)
            self.assertEqual(1, len(completed))
            self.assertEqual(42, completed[0]["revision"])
            self.assertEqual([{"board_id": "board-1", "value": "saved"}], saver.payloads)
        finally:
            coordinator.shutdown(timeout_ms=2000)

    def test_newer_save_for_same_board_is_final_write(self):
        coordinator = SaveCoordinator(_DummyLogger())
        saver = _RecordingSaver(delay=0.05)
        try:
            self.assertTrue(
                coordinator.enqueue(
                    board_id="board-1",
                    payload={"board_id": "board-1", "value": "old"},
                    saver=saver,
                    revision=1,
                )
            )
            self.assertTrue(
                coordinator.enqueue(
                    board_id="board-1",
                    payload={"board_id": "board-1", "value": "new"},
                    saver=saver,
                    revision=2,
                )
            )

            self.assertTrue(coordinator.flush(timeout_ms=3000))
            completed, failed = coordinator.consume_results()

            self.assertFalse(failed)
            self.assertEqual(2, completed[-1]["revision"])
            self.assertEqual({"board_id": "board-1", "value": "new"}, saver.payloads[-1])
        finally:
            coordinator.shutdown(timeout_ms=2000)


if __name__ == "__main__":
    unittest.main()
