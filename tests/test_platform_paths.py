import os
import tempfile
import unittest
from unittest.mock import patch

from common.platform_paths import (
    resolve_default_app_directory,
    validate_portable_path_segment,
)


class PlatformPathTests(unittest.TestCase):
    def test_resolve_default_app_directory_prefers_legacy_state_when_modern_is_empty(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            modern = os.path.join(temp_dir, "modern")
            legacy = os.path.join(temp_dir, "legacy")
            os.makedirs(legacy, exist_ok=True)
            with open(os.path.join(legacy, "config.json"), "w", encoding="utf-8") as handle:
                handle.write("{}")

            with patch(
                "common.platform_paths.platform_app_config_directory",
                return_value=modern,
            ), patch(
                "common.platform_paths.legacy_documents_app_directory",
                return_value=legacy,
            ):
                self.assertEqual(resolve_default_app_directory("KanbanPMS"), legacy)

    def test_resolve_default_app_directory_prefers_modern_state_when_present(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            modern = os.path.join(temp_dir, "modern")
            legacy = os.path.join(temp_dir, "legacy")
            os.makedirs(modern, exist_ok=True)
            os.makedirs(legacy, exist_ok=True)
            with open(os.path.join(modern, "config.json"), "w", encoding="utf-8") as handle:
                handle.write("{}")
            with open(os.path.join(legacy, "config.json"), "w", encoding="utf-8") as handle:
                handle.write("{}")

            with patch(
                "common.platform_paths.platform_app_config_directory",
                return_value=modern,
            ), patch(
                "common.platform_paths.legacy_documents_app_directory",
                return_value=legacy,
            ):
                self.assertEqual(resolve_default_app_directory("KanbanPMS"), modern)

    def test_validate_portable_path_segment_rejects_reserved_windows_names(self):
        with self.assertRaises(ValueError):
            validate_portable_path_segment("CON", label="Category name")

    def test_validate_portable_path_segment_accepts_normal_name(self):
        self.assertEqual(
            validate_portable_path_segment("Later Tasks", label="Category name"),
            "Later Tasks",
        )


if __name__ == "__main__":
    unittest.main()
