import json
import os
import re
import tempfile
import unittest

from common.assets import ensureAssetDirectory
from common.common import migrate_board_payload
from common.import_export import export_board, import_board


class AssetImportExportTests(unittest.TestCase):
    def test_export_and_import_rewrite_managed_asset_paths(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root = os.path.join(temp_dir, "data")
            exported_root = os.path.join(temp_dir, "export")
            imported_root = os.path.join(temp_dir, "imported")
            os.makedirs(exported_root, exist_ok=True)
            os.makedirs(imported_root, exist_ok=True)

            asset_dir = ensureAssetDirectory(data_root)
            asset_name = "asset-test.png"
            asset_path = os.path.join(asset_dir, asset_name)
            with open(asset_path, "wb") as handle:
                handle.write(b"png-data")

            payload = migrate_board_payload(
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

            export_file = os.path.join(exported_root, "board.json")
            export_board(payload, export_file, data_root=data_root, rewrite_assets=True)

            with open(export_file, "r", encoding="utf-8") as handle:
                exported = json.load(handle)
            exported_text = exported["boards"][0]["columns"][0]["tasks"][0]["text"]
            self.assertIn("board_assets/asset-test.png", exported_text)
            self.assertTrue(os.path.isfile(os.path.join(exported_root, "board_assets", asset_name)))

            result = import_board(export_file, category="Later", data_root=imported_root)
            self.assertTrue(result.success)
            imported_text = result.boards[0]["columns"][0]["tasks"][0]["text"]
            self.assertIn("../_assets/", imported_text)
            self.assertNotIn("board_assets/", imported_text)

            match = re.search(r"\.\./_assets/(?P<name>[^)\s]+)", imported_text)
            self.assertIsNotNone(match)
            imported_asset = os.path.join(imported_root, "_assets", match.group("name"))
            self.assertTrue(os.path.isfile(imported_asset))


if __name__ == "__main__":
    unittest.main()
