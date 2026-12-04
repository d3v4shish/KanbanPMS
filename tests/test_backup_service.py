import os
import tempfile
import unittest
import zipfile

from common.backup_service import BackupService


class BackupServiceTests(unittest.TestCase):
    def test_backup_zip_includes_expected_files_and_skips_transient_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root = os.path.join(temp_dir, "data")
            backup_dir = os.path.join(data_root, "_backups")
            config_root = os.path.join(temp_dir, "config")
            os.makedirs(os.path.join(data_root, "Later"), exist_ok=True)
            os.makedirs(os.path.join(data_root, "_assets"), exist_ok=True)
            os.makedirs(os.path.join(data_root, "_templates"), exist_ok=True)
            os.makedirs(config_root, exist_ok=True)

            expected_files = {
                os.path.join(data_root, "Later", "board.json"): "{}",
                os.path.join(data_root, "_templates", "template.json"): "{}",
            }
            for path, content in expected_files.items():
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(content)
            with open(os.path.join(data_root, "_assets", "image.png"), "wb") as handle:
                handle.write(b"img")
            with open(os.path.join(data_root, ".kanban.lock"), "w", encoding="utf-8") as handle:
                handle.write("{}")
            with open(os.path.join(data_root, "Later", "board.json.tmp"), "w", encoding="utf-8") as handle:
                handle.write("{}")
            with open(os.path.join(data_root, "Later", "board.json.bak1"), "w", encoding="utf-8") as handle:
                handle.write("{}")
            config_json = os.path.join(config_root, "config.json")
            styles_qss = os.path.join(config_root, "styles.qss")
            markdown_css = os.path.join(config_root, "markdown.css")
            for path, content in (
                (config_json, "{}"),
                (styles_qss, "QWidget {}"),
                (markdown_css, "body {}"),
            ):
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(content)

            service = BackupService(
                data_root=data_root,
                backup_dir=backup_dir,
                config_files=[
                    {"path": config_json, "archive_name": "config.json"},
                    {"path": styles_qss, "archive_name": "styles.qss"},
                    {"path": markdown_css, "archive_name": "markdown.css"},
                ],
            )
            archive_path = service.createBackup(reason="scheduled", flush=False)

            self.assertTrue(os.path.isfile(archive_path))
            with zipfile.ZipFile(archive_path, "r") as archive:
                names = set(archive.namelist())

            self.assertIn("data/Later/board.json", names)
            self.assertIn("data/_assets/image.png", names)
            self.assertIn("data/_templates/template.json", names)
            self.assertIn("config/config.json", names)
            self.assertIn("config/styles.qss", names)
            self.assertIn("config/markdown.css", names)
            self.assertNotIn("data/.kanban.lock", names)
            self.assertNotIn("data/Later/board.json.tmp", names)
            self.assertNotIn("data/Later/board.json.bak1", names)
            self.assertFalse(any(name.startswith("data/_backups/") for name in names))

    def test_prune_backups_retains_newest_twenty(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = BackupService(data_root=temp_dir, backup_dir=temp_dir)
            managed = [f"kanbanpms-backup-20261201T120000000000Z-{index:08x}.zip" for index in range(22)]
            unrelated = ["reports.zip", "kanbanpms-backup-manual.zip", f"{managed[-1]}.tmp", "newer.zip"]
            for index, name in enumerate([*unrelated[:3], *managed, unrelated[-1]]):
                path = os.path.join(temp_dir, name)
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("fixture.txt", name)
                os.utime(path, (100 + index, 100 + index))

            service.pruneBackups()
            self.assertCountEqual(os.listdir(temp_dir), [*managed[2:], *unrelated])
            self.assertEqual(service.latestBackupPath(), os.path.join(temp_dir, managed[-1]))

    def test_latest_backup_path_ignores_unrelated_zips(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = BackupService(data_root=temp_dir, backup_dir=temp_dir)
            unrelated = os.path.join(temp_dir, "reports.zip")
            with zipfile.ZipFile(unrelated, "w") as archive:
                archive.writestr("fixture.txt", "report")
            self.assertEqual(service.latestBackupPath(), "")

            link = os.path.join(temp_dir, "kanbanpms-backup-20261201T120000000000Z-00000000.zip")
            try:
                os.symlink(unrelated, link)
            except (NotImplementedError, OSError):
                self.skipTest("This environment cannot create a symlink.")
            self.assertEqual(service.latestBackupPath(), "")

    def test_flush_failure_aborts_backup(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root = os.path.join(temp_dir, "data")
            backup_dir = os.path.join(temp_dir, "backups")
            os.makedirs(data_root, exist_ok=True)
            with open(os.path.join(data_root, "board.json"), "w", encoding="utf-8") as handle:
                handle.write("{}")

            service = BackupService(
                data_root=data_root,
                backup_dir=backup_dir,
                flush_callback=lambda: False,
            )

            with self.assertRaises(RuntimeError):
                service.createBackup(reason="scheduled", flush=True)

            self.assertFalse(any(name.endswith(".zip") for name in os.listdir(backup_dir)))
            self.assertFalse(any(name.endswith(".tmp") for name in os.listdir(backup_dir)))

    def test_backups_created_in_same_second_have_unique_names(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_root = os.path.join(temp_dir, "data")
            backup_dir = os.path.join(temp_dir, "backups")
            os.makedirs(data_root, exist_ok=True)
            with open(os.path.join(data_root, "board.json"), "w", encoding="utf-8") as handle:
                handle.write("{}")

            service = BackupService(data_root=data_root, backup_dir=backup_dir)

            first = service.createBackup(reason="manual", flush=False)
            second = service.createBackup(reason="manual", flush=False)

            self.assertNotEqual(os.path.basename(first), os.path.basename(second))
            self.assertTrue(os.path.isfile(first))
            self.assertTrue(os.path.isfile(second))
            self.assertIn(service.latestBackupPath(), (first, second))
            self.assertFalse(any(name.endswith(".tmp") for name in os.listdir(backup_dir)))


if __name__ == "__main__":
    unittest.main()
