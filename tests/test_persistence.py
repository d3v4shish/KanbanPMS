import json
import os
import tempfile
import threading
import time
import unittest

from common.common import (
    SCHEMA_VERSION,
    Saver,
    mergeColumnTypeCatalogs,
    migrate_board_payload,
    normalizeColumnTypeCatalog,
    normalizeColumnTypeCatalogOverrides,
    validate_board_payload,
)


class PersistenceTests(unittest.TestCase):
    def _write_payload(self, directory, file_name, payload):
        with open(os.path.join(directory, file_name), "w", encoding="utf-8") as handle:
            json.dump(payload, handle)

    def test_migrate_legacy_board_payload(self):
        legacy_payload = {
            "index": 0,
            "board_name": "Jobs",
            "columns": [
                {
                    "column_name": "todo",
                    "tasks": [
                        "Task One",
                        {"text": "Task Two", "priority": "high"},
                    ],
                }
            ],
        }
        migrated = migrate_board_payload(legacy_payload)
        self.assertEqual(migrated["schema_version"], SCHEMA_VERSION)
        self.assertTrue(migrated["board_id"].startswith("board-"))
        self.assertFalse(migrated["archived"])
        self.assertEqual(migrated["archived_at"], "")
        self.assertEqual(migrated["archived_from_category"], "")
        self.assertFalse(migrated["pinned"])
        self.assertIn("column_type_catalog_overrides", migrated)
        self.assertEqual(migrated["column_type_catalog_overrides"], {})
        self.assertTrue(migrated["columns"][0]["column_id"].startswith("column-"))
        self.assertEqual(migrated["columns"][0]["column_type"], "")
        self.assertTrue(migrated["columns"][0]["tasks"][0]["task_id"].startswith("task-"))
        self.assertEqual(migrated["columns"][0]["tasks"][0]["position"], 0)

    def test_validate_payload_roundtrip_with_archive_fields(self):
        payload = migrate_board_payload(
            {
                "index": 1,
                "board_name": "Test",
                "archived": True,
                "archived_at": "2026-04-10T10:00:00+00:00",
                "archived_from_category": "Urgent",
                "pinned": True,
                "columns": [{"column_name": "todo", "tasks": ["A"]}],
            }
        )
        validated = validate_board_payload(payload)
        dumped = json.dumps(validated)
        self.assertIn(f'"schema_version": {SCHEMA_VERSION}', dumped)
        self.assertEqual(validated["board_name"], "Test")
        self.assertTrue(validated["archived"])
        self.assertEqual(validated["archived_at"], "2026-04-10T10:00:00+00:00")
        self.assertEqual(validated["archived_from_category"], "Urgent")
        self.assertTrue(validated["pinned"])

    def test_column_type_catalog_and_explicit_override_roundtrip(self):
        payload = migrate_board_payload(
            {
                "index": 0,
                "board_name": "Pipeline",
                "column_type_catalog": {
                    "ship": {
                        "label": "Shipped",
                        "aliases": ["released"],
                        "accent_color": "#336699",
                        "builtin": False,
                    }
                },
                "columns": [
                    {
                        "column_name": "Released",
                        "column_type": "ship",
                        "accent_color": "",
                        "tasks": ["Deploy"],
                    }
                ],
            }
        )

        validated = validate_board_payload(payload)

        self.assertEqual(validated["columns"][0]["column_type"], "ship")
        self.assertEqual(validated["column_type_catalog_overrides"]["ship"]["label"], "Shipped")
        self.assertEqual(validated["column_type_catalog_overrides"]["ship"]["accent_color"], "#336699")

    def test_board_local_overrides_beat_global_catalog(self):
        global_catalog = normalizeColumnTypeCatalog(
            {
                "ship": {
                    "label": "Shipped",
                    "aliases": ["released"],
                    "accent_color": "#112233",
                    "builtin": False,
                }
            },
            require_defaults=True,
        )
        local_overrides = normalizeColumnTypeCatalogOverrides(
            {
                "ship": {
                    "label": "Board Ship",
                    "aliases": ["done shipping"],
                    "accent_color": "#445566",
                    "builtin": False,
                }
            }
        )

        merged = mergeColumnTypeCatalogs(global_catalog, local_overrides)

        self.assertEqual(merged["ship"]["label"], "Board Ship")
        self.assertEqual(merged["ship"]["accent_color"], "#445566")

    def test_legacy_board_catalog_is_migrated_into_local_overrides(self):
        payload = migrate_board_payload(
            {
                "board_name": "Legacy Board",
                "column_type_catalog": {
                    "ship": {
                        "label": "Shipped",
                        "aliases": ["released"],
                        "accent_color": "#336699",
                        "builtin": False,
                    }
                },
                "columns": [{"column_name": "Released", "tasks": ["A"]}],
            }
        )

        self.assertIn("ship", payload["column_type_catalog_overrides"])
        self.assertNotIn("column_type_catalog", payload)

    def test_duplicate_aliases_are_rejected_within_catalog(self):
        with self.assertRaisesRegex(ValueError, "Alias 'done'"):
            normalizeColumnTypeCatalog(
                {
                    "done": {"label": "Done", "aliases": ["done"], "accent_color": "#63a06d", "builtin": True},
                    "ship": {"label": "Ship", "aliases": ["done"], "accent_color": "#336699", "builtin": False},
                },
                require_defaults=False,
            )

    def test_saver_delete_removes_backups_and_temp_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            saver = Saver(temp_dir)
            saver.setBoardName("Board", 0, board_id="board-delete-test")
            payload = migrate_board_payload(
                {
                    "board_id": "board-delete-test",
                    "board_name": "Board",
                    "columns": [{"column_name": "todo", "tasks": ["A"]}],
                }
            )
            saver.save(payload)
            with open(saver.tempPath(), "w", encoding="utf-8") as handle:
                handle.write("{}")
            for backup_path in saver.backupPaths():
                with open(backup_path, "w", encoding="utf-8") as handle:
                    handle.write("{}")

            saver.delete()

            self.assertFalse(os.path.exists(saver.path()))
            self.assertFalse(os.path.exists(saver.tempPath()))
            for backup_path in saver.backupPaths():
                self.assertFalse(os.path.exists(backup_path))

    def test_saver_load_keeps_order_and_migration_flags_with_parallel_reads(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            self._write_payload(
                temp_dir,
                "board-third.json",
                migrate_board_payload(
                    {
                        "index": 2,
                        "board_id": "board-third",
                        "board_name": "Third",
                        "columns": [],
                    }
                ),
            )
            self._write_payload(
                temp_dir,
                "board-legacy.json",
                {
                    "index": 1,
                    "board_name": "Second",
                    "columns": [],
                },
            )
            self._write_payload(
                temp_dir,
                "board-first.json",
                migrate_board_payload(
                    {
                        "index": 0,
                        "board_id": "board-first",
                        "board_name": "First",
                        "columns": [],
                    }
                ),
            )

            loaded = Saver(temp_dir).load()

            self.assertEqual([board["board_name"] for board in loaded], ["First", "Second", "Third"])
            self.assertFalse(loaded[0]["_needs_migration_writeback"])
            self.assertTrue(loaded[1]["_needs_migration_writeback"])
            self.assertEqual(loaded[1]["board_id"], "board-legacy")
            self.assertFalse(loaded[2]["_needs_migration_writeback"])

    def test_saver_load_recovers_from_backup_with_parallel_reads(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            recovered_payload = migrate_board_payload(
                {
                    "index": 0,
                    "board_id": "board-recover",
                    "board_name": "Recovered",
                    "columns": [],
                }
            )
            self._write_payload(temp_dir, "board-recover.json.bak1", recovered_payload)
            with open(os.path.join(temp_dir, "board-recover.json"), "w", encoding="utf-8") as handle:
                handle.write("{invalid json")
            self._write_payload(
                temp_dir,
                "board-other.json",
                migrate_board_payload(
                    {
                        "index": 1,
                        "board_id": "board-other",
                        "board_name": "Other",
                        "columns": [],
                    }
                ),
            )

            loaded = Saver(temp_dir).load()

            self.assertEqual([board["board_name"] for board in loaded], ["Recovered", "Other"])

    def test_saver_read_all_files_uses_bounded_parallel_workers(self):
        thread_ids = set()
        thread_lock = threading.Lock()

        class RecordingSaver(Saver):
            def _boardLoadWorkerCount(self, file_count):
                return min(4, file_count)

            def _loadRecoverableBoardFile(self, file_path):
                with thread_lock:
                    thread_ids.add(threading.get_ident())
                time.sleep(0.01)
                return super()._loadRecoverableBoardFile(file_path)

        with tempfile.TemporaryDirectory() as temp_dir:
            for index in range(8):
                self._write_payload(
                    temp_dir,
                    f"board-{index}.json",
                    migrate_board_payload(
                        {
                            "index": index,
                            "board_id": f"board-{index}",
                            "board_name": f"Board {index}",
                            "columns": [],
                        }
                    ),
                )

            loaded = RecordingSaver(temp_dir).load()

            self.assertEqual(len(loaded), 8)
            self.assertGreater(len(thread_ids), 1)


if __name__ == "__main__":
    unittest.main()
