import json
import os
import tempfile
import unittest

from benchmarks.generate_fixture import (
    FIXTURE_CATEGORY,
    FIXTURE_PRIMARY_BOARD,
    build_fixture,
    fixture_target,
    write_fixture,
)
from benchmarks.workspace_seed import seed_export_into_workspace


class BenchmarkFixtureTests(unittest.TestCase):
    def test_build_fixture_contains_primary_board(self):
        fixture = build_fixture("smoke")
        self.assertEqual(fixture["category"], FIXTURE_CATEGORY)
        self.assertTrue(
            any(board["board_name"] == FIXTURE_PRIMARY_BOARD for board in fixture["boards"])
        )

    def test_fixture_target_uses_metadata(self):
        target = fixture_target(build_fixture("many_files_2000"))
        self.assertEqual(target["category"], "Load Category 01")
        self.assertEqual(target["board_name"], "Load Board 01-0001")

    def test_seed_export_into_workspace_writes_board_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            export_file = os.path.join(temp_dir, "fixture.json")
            workspace_root = os.path.join(temp_dir, "workspace")
            write_fixture(export_file, scenario="smoke")
            result = seed_export_into_workspace(export_file, workspace_root)
            self.assertEqual(result["category"], FIXTURE_CATEGORY)
            category_dir = os.path.join(workspace_root, FIXTURE_CATEGORY)
            self.assertTrue(os.path.isdir(category_dir))
            board_files = [name for name in os.listdir(category_dir) if name.endswith(".json")]
            self.assertGreaterEqual(len(board_files), 2)
            with open(os.path.join(category_dir, board_files[0]), "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            self.assertEqual(payload["schema_version"], fixture_schema_version())

    def test_seed_workspace_fixture_writes_multiple_categories(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            export_file = os.path.join(temp_dir, "workspace_fixture.json")
            workspace_root = os.path.join(temp_dir, "workspace")
            write_fixture(export_file, scenario="many_files_2000")
            result = seed_export_into_workspace(export_file, workspace_root)
            self.assertEqual(len(result["categories"]), 10)
            self.assertEqual(result["count"], 2000)
            first_category = os.path.join(workspace_root, "Load Category 01")
            self.assertTrue(os.path.isdir(first_category))
            board_files = [name for name in os.listdir(first_category) if name.endswith(".json")]
            self.assertEqual(len(board_files), 200)


def fixture_schema_version():
    fixture = build_fixture("smoke")
    return fixture["schema_version"]


if __name__ == "__main__":
    unittest.main()
