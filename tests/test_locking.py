import json
import os
import tempfile
import time
import unittest

from common.locking import (
    acquire_category_lock,
    force_remove_category_lock,
    inspect_category_lock,
    release_category_lock,
)


class LockingTests(unittest.TestCase):
    def test_acquire_and_release_lock(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            lock = acquire_category_lock(temp_dir)
            self.assertIsNotNone(lock)

            second = acquire_category_lock(temp_dir)
            self.assertIsNone(second)

            release_category_lock(lock)
            third = acquire_category_lock(temp_dir)
            self.assertIsNotNone(third)
            release_category_lock(third)

    def test_inspect_existing_lock_returns_metadata(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            lock = acquire_category_lock(temp_dir)
            self.assertIsNotNone(lock)

            info = inspect_category_lock(temp_dir)
            self.assertTrue(info.exists)
            self.assertTrue(info.lock_path.endswith(".kanban.lock"))
            self.assertEqual(info.pid, os.getpid())
            self.assertTrue(info.host)
            self.assertIsNotNone(info.acquired_at)
            self.assertTrue(info.is_active)
            self.assertFalse(info.is_stale)

            release_category_lock(lock)

    def test_force_remove_deletes_lock_and_allows_reacquire(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            lock = acquire_category_lock(temp_dir)
            self.assertIsNotNone(lock)

            removed = force_remove_category_lock(temp_dir)
            self.assertTrue(removed)

            info = inspect_category_lock(temp_dir)
            self.assertFalse(info.exists)

            reacquired = acquire_category_lock(temp_dir)
            self.assertIsNotNone(reacquired)
            release_category_lock(reacquired)

    def test_inspect_marks_stale_lock(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            lock_path = os.path.join(temp_dir, ".kanban.lock")
            with open(lock_path, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "token": "stale-token",
                        "pid": os.getpid(),
                        "host": "test-host",
                        "acquired_at": time.time() - (25 * 60 * 60),
                    },
                    handle,
                )

            info = inspect_category_lock(temp_dir)
            self.assertTrue(info.exists)
            self.assertEqual(info.pid, os.getpid())
            self.assertEqual(info.host, "test-host")
            self.assertTrue(info.is_stale)
            self.assertFalse(info.is_active)

    def test_inspect_marks_dead_owner_lock(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            lock_path = os.path.join(temp_dir, ".kanban.lock")
            with open(lock_path, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "token": "dead-owner",
                        "pid": 999999,
                        "host": "test-host",
                        "acquired_at": time.time(),
                    },
                    handle,
                )

            info = inspect_category_lock(temp_dir)
            self.assertTrue(info.exists)
            self.assertEqual(info.pid, 999999)
            self.assertEqual(info.host, "test-host")
            self.assertFalse(info.is_stale)
            self.assertFalse(info.is_active)


if __name__ == "__main__":
    unittest.main()
