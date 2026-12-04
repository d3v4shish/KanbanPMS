import importlib
import json
import os
import tempfile
import unittest
from unittest.mock import patch


class ConfigSettingsTests(unittest.TestCase):
    def _reload_config_module(self):
        import common.config as config_module

        return importlib.reload(config_module)

    def _set_profile_envs(self, temp_dir):
        names = (
            "HOME",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "XDG_CONFIG_HOME",
            "XDG_DATA_HOME",
            "XDG_DOCUMENTS_DIR",
        )
        original = {name: os.environ.get(name) for name in names}
        os.environ["HOME"] = temp_dir
        os.environ["USERPROFILE"] = temp_dir
        os.environ["APPDATA"] = os.path.join(temp_dir, "AppData", "Roaming")
        os.environ["LOCALAPPDATA"] = os.path.join(temp_dir, "AppData", "Local")
        os.environ["XDG_CONFIG_HOME"] = os.path.join(temp_dir, ".config")
        os.environ["XDG_DATA_HOME"] = os.path.join(temp_dir, ".local", "share")
        os.environ["XDG_DOCUMENTS_DIR"] = os.path.join(temp_dir, "Documents")
        return original

    def _restore_profile_envs(self, original):
        for name, value in original.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        self._reload_config_module()

    def test_style_preset_and_category_sort_persist(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                self.assertEqual(cfg.getTheme(), "terracotta")
                self.assertEqual(cfg.getStylePreset(), "classic gtk")
                self.assertEqual(cfg.getCategoryBoardSort("Later")["mode"], "manual")
                self.assertEqual(cfg.getCategoryBoardSort("Later")["selected_column_name"], "")

                cfg.setStylePreset("bento")
                cfg.setCategoryBoardSort(
                    "Later",
                    {"mode": "selected_column", "selected_column_name": "in-progress"},
                )

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                self.assertEqual(cfg.getStylePreset(), "bento")
                self.assertEqual(cfg.getCategoryBoardSort("Later")["mode"], "selected_column")
                self.assertEqual(cfg.getCategoryBoardSort("Later")["selected_column_name"], "in-progress")
        finally:
            self._restore_profile_envs(original_env or {})

    def test_theme_migration_and_restart(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)
                cfg = self._reload_config_module().Config()
                cfg.setStylePreset("bento")
                cfg.setUiTextColor("#123456")
                path = cfg.config_path.filename()
                profile = cfg.getConfigSnapshot()
                cases = (
                    ("paper", "terracotta"), ("linen", "terracotta"),
                    (" Classic GTK ", "cool gray"), ("matte", "black"), ("ash", "black"),
                    ("harbor", "blueprint"), ("spruce", "blueprint"), ("unknown", "terracotta"),
                    (None, "terracotta"),
                )
                for saved, expected in cases:
                    with self.subTest(saved=saved):
                        snapshot = dict(profile)
                        if saved is None:
                            snapshot.pop("Theme")
                        else:
                            snapshot["Theme"] = saved
                        with open(path, "w", encoding="utf-8") as handle:
                            json.dump(snapshot, handle)
                        cfg.reloadConfigFromDisk()
                        self.assertEqual(cfg.getTheme(), expected)
                        with open(path, encoding="utf-8") as handle:
                            self.assertEqual(json.load(handle)["Theme"], expected)
                        self.assertEqual(cfg.getStylePreset(), "bento")
                        self.assertEqual(cfg.getUiTextColor(), "#123456")
                for theme in ("terracotta", "cool gray", "black", "blueprint"):
                    cfg.setTheme(theme)
                    cfg = self._reload_config_module().Config()
                    self.assertEqual(cfg.getTheme(), theme)
                self.assertEqual(cfg.replaceConfig({**profile, "Theme": "ash"})["Theme"], "black")
        finally:
            self._restore_profile_envs(original_env or {})

    def test_ui_appearance_settings_replace_and_reload_persist(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                cfg.setUiFontScale(1.15)
                cfg.setUiTextColor("#112233")
                cfg.setBoardHeadingFontFamily("Trebuchet MS")

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                self.assertEqual(cfg.getUiFontScale(), 1.15)
                self.assertEqual(cfg.getUiTextColor(), "#112233")
                self.assertEqual(cfg.getBoardHeadingFontFamily(), "Trebuchet MS")

                replaced = cfg.replaceConfig(
                    {
                        **cfg.getConfigSnapshot(),
                        "UiFontScale": 1.25,
                        "UiTextColor": "#445566",
                        "BoardHeadingFontFamily": "Arial",
                    }
                )
                self.assertEqual(replaced["UiFontScale"], 1.25)
                self.assertEqual(replaced["UiTextColor"], "#445566")
                self.assertEqual(replaced["BoardHeadingFontFamily"], "Arial")

                config_path = cfg.config_path.filename()
                with open(config_path, "r", encoding="utf-8") as handle:
                    snapshot = json.load(handle)
                snapshot["UiFontScale"] = 1.35
                snapshot["UiTextColor"] = "#abcdef"
                snapshot["BoardHeadingFontFamily"] = "Bahnschrift SemiCondensed"
                with open(config_path, "w", encoding="utf-8") as handle:
                    json.dump(snapshot, handle, ensure_ascii=False, indent=2)

                reloaded = cfg.reloadConfigFromDisk()
                self.assertEqual(reloaded["UiFontScale"], 1.35)
                self.assertEqual(reloaded["UiTextColor"], "#abcdef")
                self.assertEqual(reloaded["BoardHeadingFontFamily"], "Bahnschrift SemiCondensed")
        finally:
            self._restore_profile_envs(original_env or {})

    def test_retired_presets_migrate_on_load_and_reload(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)
                cfg = self._reload_config_module().Config()
                cfg.setTheme("terracotta")
                path = cfg.config_path.filename()
                original = cfg.getConfigSnapshot()
                for preset in ("default", " Compact ", "comfortable", "lined", "unknown", "", None, []):
                    with self.subTest(preset=preset):
                        with open(path, "w", encoding="utf-8") as handle:
                            json.dump({**original, "StylePreset": preset}, handle)
                        cfg.reloadConfigFromDisk()
                        self.assertEqual(cfg.getStylePreset(), "classic gtk")
                        self.assertEqual(cfg.getTheme(), "terracotta")
                        with open(path, encoding="utf-8") as handle:
                            self.assertEqual(json.load(handle)["StylePreset"], "classic gtk")
                missing = {key: value for key, value in original.items() if key != "StylePreset"}
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(missing, handle)
                self.assertEqual(self._reload_config_module().Config().getStylePreset(), "classic gtk")
                self.assertEqual(cfg.replaceConfig({**original, "StylePreset": " BENTO "})["StylePreset"], "bento")
                cfg.setStylePreset("lined")
                self.assertEqual(cfg.getConfigSnapshot()["StylePreset"], "classic gtk")
        finally:
            self._restore_profile_envs(original_env or {})

    def test_desktop_integration_settings_replace_and_reload_persist(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                self.assertFalse(cfg.getCloseToTray())
                self.assertFalse(cfg.getStartOnStartup())

                cfg.setCloseToTray(True)
                cfg.setStartOnStartup(True)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                self.assertTrue(cfg.getCloseToTray())
                self.assertTrue(cfg.getStartOnStartup())

                replaced = cfg.replaceConfig(
                    {
                        **cfg.getConfigSnapshot(),
                        "CloseToTray": False,
                        "StartOnStartup": False,
                    }
                )
                self.assertFalse(replaced["CloseToTray"])
                self.assertFalse(replaced["StartOnStartup"])

                config_path = cfg.config_path.filename()
                with open(config_path, "r", encoding="utf-8") as handle:
                    snapshot = json.load(handle)
                snapshot["CloseToTray"] = "yes"
                snapshot["StartOnStartup"] = "1"
                with open(config_path, "w", encoding="utf-8") as handle:
                    json.dump(snapshot, handle, ensure_ascii=False, indent=2)

                reloaded = cfg.reloadConfigFromDisk()
                self.assertTrue(reloaded["CloseToTray"])
                self.assertTrue(reloaded["StartOnStartup"])
        finally:
            self._restore_profile_envs(original_env or {})

    def test_onboarding_tour_completed_persists(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                self.assertFalse(cfg.getOnboardingTourCompleted())

                cfg.setOnboardingTourCompleted(True)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                self.assertTrue(cfg.getOnboardingTourCompleted())

                replaced = cfg.replaceConfig(
                    {
                        **cfg.getConfigSnapshot(),
                        "OnboardingTourCompleted": False,
                    }
                )
                self.assertFalse(replaced["OnboardingTourCompleted"])

                config_path = cfg.config_path.filename()
                with open(config_path, "r", encoding="utf-8") as handle:
                    snapshot = json.load(handle)
                snapshot["OnboardingTourCompleted"] = "yes"
                with open(config_path, "w", encoding="utf-8") as handle:
                    json.dump(snapshot, handle, ensure_ascii=False, indent=2)

                reloaded = cfg.reloadConfigFromDisk()
                self.assertTrue(reloaded["OnboardingTourCompleted"])
        finally:
            self._restore_profile_envs(original_env or {})

    def test_data_directory_fallback_does_not_overwrite_configured_path(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                configured_dir = os.path.join(temp_dir, "external-data")
                fallback_dir = cfg.config_path.dataDirectoryPath()
                cfg.replaceConfig(
                    {
                        **cfg.getConfigSnapshot(),
                        "DataStorageDirectory": configured_dir,
                    }
                )

                original_ensure = cfg._ensureWritableDirectory

                def fake_ensure(path):
                    if os.path.abspath(path) == os.path.abspath(configured_dir):
                        raise PermissionError("transient lock")
                    return original_ensure(path)

                cfg._ensureWritableDirectory = fake_ensure

                selected = cfg.getDataDirectory()
                self.assertEqual(os.path.abspath(selected), os.path.abspath(fallback_dir))
                self.assertEqual(
                    os.path.abspath(cfg.getConfigSnapshot()["DataStorageDirectory"]),
                    os.path.abspath(configured_dir),
                )

                with open(cfg.config_path.filename(), "r", encoding="utf-8") as handle:
                    persisted = json.load(handle)
                self.assertEqual(
                    os.path.abspath(persisted["DataStorageDirectory"]),
                    os.path.abspath(configured_dir),
                )
        finally:
            self._restore_profile_envs(original_env or {})

    def test_backup_directory_and_global_column_type_catalog_persist(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                custom_backup = os.path.join(temp_dir, "custom-backups")
                cfg.setBackupDirectory(custom_backup)
                cfg.setGlobalColumnTypeCatalog(
                    {
                        **cfg.getGlobalColumnTypeCatalog(),
                        "ship": {
                            "label": "Shipped",
                            "aliases": ["released"],
                            "accent_color": "#336699",
                            "builtin": False,
                        },
                    }
                )

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                self.assertEqual(os.path.abspath(cfg.getConfiguredBackupDirectory()), os.path.abspath(custom_backup))
                self.assertEqual(cfg.getGlobalColumnTypeCatalog()["ship"]["accent_color"], "#336699")

                replaced = cfg.replaceConfig(
                    {
                        **cfg.getConfigSnapshot(),
                        "BackupDirectory": os.path.join(temp_dir, "replaced-backups"),
                        "GlobalColumnTypeCatalog": {
                            **cfg.getGlobalColumnTypeCatalog(),
                            "review": {
                                "label": "Review",
                                "aliases": ["qa", "verify"],
                                "accent_color": "#224466",
                                "builtin": True,
                            },
                        },
                    }
                )
                self.assertEqual(
                    os.path.abspath(replaced["BackupDirectory"]),
                    os.path.abspath(os.path.join(temp_dir, "replaced-backups")),
                )
                self.assertEqual(replaced["GlobalColumnTypeCatalog"]["review"]["accent_color"], "#224466")

                config_path = cfg.config_path.filename()
                with open(config_path, "r", encoding="utf-8") as handle:
                    snapshot = json.load(handle)
                snapshot["BackupDirectory"] = os.path.join(temp_dir, "disk-backups")
                snapshot["GlobalColumnTypeCatalog"]["todo"] = {
                    "label": "Todo",
                    "aliases": ["todo", "next"],
                    "accent_color": "#1188aa",
                    "builtin": True,
                }
                with open(config_path, "w", encoding="utf-8") as handle:
                    json.dump(snapshot, handle, ensure_ascii=False, indent=2)

                reloaded = cfg.reloadConfigFromDisk()
                self.assertEqual(
                    os.path.abspath(reloaded["BackupDirectory"]),
                    os.path.abspath(os.path.join(temp_dir, "disk-backups")),
                )
                self.assertEqual(reloaded["GlobalColumnTypeCatalog"]["todo"]["accent_color"], "#1188aa")
        finally:
            self._restore_profile_envs(original_env or {})

    def test_backup_directory_fallback_does_not_overwrite_configured_path(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)

                config_module = self._reload_config_module()
                cfg = config_module.Config()
                configured_dir = os.path.join(temp_dir, "custom-backups")
                fallback_dir = cfg.getDefaultBackupDirectory()
                cfg.replaceConfig(
                    {
                        **cfg.getConfigSnapshot(),
                        "BackupDirectory": configured_dir,
                    }
                )

                original_ensure = cfg._ensureWritableDirectory

                def fake_ensure(path):
                    if os.path.abspath(path) == os.path.abspath(configured_dir):
                        raise PermissionError("transient lock")
                    return original_ensure(path)

                cfg._ensureWritableDirectory = fake_ensure

                resolution = cfg.getBackupDirectoryResolution()
                self.assertEqual(os.path.abspath(resolution["effective"]), os.path.abspath(fallback_dir))
                self.assertEqual(
                    os.path.abspath(cfg.getConfigSnapshot()["BackupDirectory"]),
                    os.path.abspath(configured_dir),
                )

                with open(cfg.config_path.filename(), "r", encoding="utf-8") as handle:
                    persisted = json.load(handle)
                self.assertEqual(
                    os.path.abspath(persisted["BackupDirectory"]),
                    os.path.abspath(configured_dir),
                )
        finally:
            self._restore_profile_envs(original_env or {})

    def test_config_write_lock_does_not_raise(self):
        original_env = None
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                original_env = self._set_profile_envs(temp_dir)

                config_module = self._reload_config_module()
                cfg = config_module.Config()

                with patch("common.config.writeJson", side_effect=PermissionError("locked")):
                    cfg.setTheme("blueprint")

                self.assertEqual(cfg.getTheme(), "blueprint")
        finally:
            self._restore_profile_envs(original_env or {})


if __name__ == "__main__":
    unittest.main()
