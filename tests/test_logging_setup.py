import logging
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from common.logging_setup import setup_logging


class LoggingSetupTests(unittest.TestCase):
    def tearDown(self):
        logging.getLogger().handlers.clear()

    def test_setup_logging_falls_back_to_pid_log_when_default_log_is_locked(self):
        created_paths = []

        def fake_handler(path, **_kwargs):
            created_paths.append(path)
            if path.endswith("kanbanpms.log"):
                raise PermissionError("locked")
            handler = Mock()
            handler.setLevel = Mock()
            handler.setFormatter = Mock()
            return handler

        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("common.logging_setup.RotatingFileHandler", side_effect=fake_handler):
                log_path = setup_logging(temp_dir, development=False)

        self.assertEqual(len(created_paths), 2)
        self.assertTrue(created_paths[0].endswith(os.path.join("logs", "kanbanpms.log")))
        self.assertTrue(created_paths[1].endswith(f"kanbanpms-{os.getpid()}.log"))
        self.assertEqual(log_path, created_paths[1])


if __name__ == "__main__":
    unittest.main()
