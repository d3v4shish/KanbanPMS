import json
import os
import re
import tempfile
import unittest

from common.assets import ensureAssetDirectory, exportedAssetDirectoryForFile
from common.common import migrate_board_payload
from common.import_export import export_category, import_board, import_category


class ImportExportTests(unittest.TestCase):
    def test_export_category_and_import_category_round_trip_multiple_boards(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root = os.path.join(temp_dir, "data")
            os.makedirs(data_root, exist_ok=True)
            payloads = [
                migrate_board_payload(
                    {
                        "board_name": "Alpha",
                        "columns": [
                            {
                                "column_name": "todo",
                                "tasks": [{"text": "Task A", "priority": "high"}],
                            }
                        ],
                    }
                ),
                migrate_board_payload(
                    {
                        "board_name": "Beta",
                        "columns": [
                            {
                                "column_name": "done",
                                "tasks": [{"text": "Task B", "priority": ""}],
                            }
                        ],
                    }
                ),
            ]
            export_file = os.path.join(temp_dir, "later_boards.json")

            export_category(payloads, export_file, category="Later", data_root=data_root, rewrite_assets=False)

            with open(export_file, "r", encoding="utf-8") as handle:
                exported = json.load(handle)

            self.assertEqual(exported["category"], "Later")
            self.assertEqual(len(exported["boards"]), 2)
            self.assertEqual([board["board_name"] for board in exported["boards"]], ["Alpha", "Beta"])

            result = import_category(export_file, category="Later", data_root=data_root)
            self.assertTrue(result.success)
            self.assertEqual(len(result.boards), 2)
            self.assertEqual([board["board_name"] for board in result.boards], ["Alpha", "Beta"])

    def test_export_category_and_import_category_rewrite_managed_asset_paths(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source_root = os.path.join(temp_dir, "source")
            import_root = os.path.join(temp_dir, "imported")
            os.makedirs(source_root, exist_ok=True)
            os.makedirs(import_root, exist_ok=True)

            asset_dir = ensureAssetDirectory(source_root)
            asset_name = "category-asset.png"
            with open(os.path.join(asset_dir, asset_name), "wb") as handle:
                handle.write(b"png-data")

            payloads = [
                migrate_board_payload(
                    {
                        "board_name": "Images",
                        "columns": [
                            {
                                "column_name": "todo",
                                "tasks": [
                                    {
                                        "text": f"Preview ![Alt](../_assets/{asset_name})",
                                        "priority": "",
                                    }
                                ],
                            }
                        ],
                    }
                )
            ]
            export_file = os.path.join(temp_dir, "category.json")

            export_category(payloads, export_file, category="Later", data_root=source_root, rewrite_assets=True)

            with open(export_file, "r", encoding="utf-8") as handle:
                exported = json.load(handle)
            exported_text = exported["boards"][0]["columns"][0]["tasks"][0]["text"]
            exported_asset_dir = exportedAssetDirectoryForFile(export_file)

            self.assertIn(f"{os.path.basename(exported_asset_dir)}/{asset_name}", exported_text)
            self.assertTrue(os.path.isfile(os.path.join(exported_asset_dir, asset_name)))

            result = import_category(export_file, category="Later", data_root=import_root)
            self.assertTrue(result.success)
            imported_text = result.boards[0]["columns"][0]["tasks"][0]["text"]
            self.assertIn("../_assets/", imported_text)
            self.assertNotIn(os.path.basename(exported_asset_dir), imported_text)

            match = re.search(r"\.\./_assets/(?P<name>[^)\s]+)", imported_text)
            self.assertIsNotNone(match)
            self.assertTrue(os.path.isfile(os.path.join(import_root, "_assets", match.group("name"))))

    def test_import_board_accepts_single_board_object_and_board_list(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            board_payload = migrate_board_payload(
                {
                    "board_name": "Solo",
                    "columns": [
                        {
                            "column_name": "todo",
                            "tasks": [{"text": "One", "priority": ""}],
                        }
                    ],
                }
            )
            board_file = os.path.join(temp_dir, "board.json")
            with open(board_file, "w", encoding="utf-8") as handle:
                json.dump(board_payload, handle, ensure_ascii=False, indent=2)

            single_result = import_board(board_file, category="Later", data_root=temp_dir)
            self.assertTrue(single_result.success)
            self.assertEqual(len(single_result.boards), 1)
            self.assertEqual(single_result.boards[0]["board_name"], "Solo")

            list_payload = [
                board_payload,
                migrate_board_payload(
                    {
                        "board_name": "Second",
                        "columns": [
                            {
                                "column_name": "done",
                                "tasks": [{"text": "Two", "priority": ""}],
                            }
                        ],
                    }
                ),
            ]
            list_file = os.path.join(temp_dir, "boards.json")
            with open(list_file, "w", encoding="utf-8") as handle:
                json.dump(list_payload, handle, ensure_ascii=False, indent=2)

            list_result = import_board(list_file, category="Later", data_root=temp_dir)
            self.assertTrue(list_result.success)
            self.assertEqual(len(list_result.boards), 2)
            self.assertEqual([board["board_name"] for board in list_result.boards], ["Solo", "Second"])


if __name__ == "__main__":
    unittest.main()
