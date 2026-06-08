import os
import plistlib
import tempfile
import unittest
from unittest.mock import patch

from common.autostart import get_start_on_login_status, set_start_on_login


class _FakeRegistryKey:
    def __init__(self, registry):
        self.registry = registry

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class _FakeWinreg:
    HKEY_CURRENT_USER = object()
    KEY_SET_VALUE = 0x0002
    KEY_READ = 0x0001
    REG_SZ = 1

    def __init__(self):
        self.values = {}

    def OpenKey(self, *_args):
        return _FakeRegistryKey(self)

    def SetValueEx(self, _key, name, _reserved, _value_type, value):
        self.values[name] = value

    def DeleteValue(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]

    def QueryValueEx(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ


class AutostartTests(unittest.TestCase):
    def test_linux_autostart_writes_and_removes_desktop_entry(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_home = os.path.join(temp_dir, ".config")
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": config_home}, clear=False):
                result = set_start_on_login(
                    "KanbanPMS",
                    True,
                    command=["/opt/KanbanPMS/KanbanPMS", "--start-hidden"],
                    platform="linux",
                )
                self.assertTrue(result["enabled"])
                self.assertTrue(os.path.isfile(result["path"]))
                with open(result["path"], "r", encoding="utf-8") as handle:
                    content = handle.read()
                self.assertIn("Type=Application", content)
                self.assertIn("Exec=/opt/KanbanPMS/KanbanPMS --start-hidden", content)

                status = get_start_on_login_status("KanbanPMS", platform="linux")
                self.assertTrue(status["enabled"])

                result = set_start_on_login("KanbanPMS", False, platform="linux")
                self.assertFalse(result["enabled"])
                self.assertFalse(os.path.exists(result["path"]))

    def test_macos_autostart_writes_and_removes_launch_agent(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.dict(os.environ, {"HOME": temp_dir}, clear=False):
                result = set_start_on_login(
                    "KanbanPMS",
                    True,
                    command=["/Applications/KanbanPMS.app/Contents/MacOS/KanbanPMS", "--start-hidden"],
                    platform="darwin",
                )
                self.assertTrue(result["enabled"])
                self.assertTrue(result["path"].endswith("com.kanbanpms.app.plist"))
                with open(result["path"], "rb") as handle:
                    payload = plistlib.load(handle)
                self.assertEqual(payload["Label"], "com.kanbanpms.app")
                self.assertEqual(payload["ProgramArguments"][-1], "--start-hidden")
                self.assertTrue(payload["RunAtLoad"])

                status = get_start_on_login_status("KanbanPMS", platform="darwin")
                self.assertTrue(status["enabled"])

                result = set_start_on_login("KanbanPMS", False, platform="darwin")
                self.assertFalse(result["enabled"])
                self.assertFalse(os.path.exists(result["path"]))

    def test_windows_autostart_updates_run_registry_value(self):
        fake_winreg = _FakeWinreg()
        with patch("common.autostart._winreg_module", return_value=fake_winreg):
            result = set_start_on_login(
                "KanbanPMS",
                True,
                command=[r"C:\Program Files\KanbanPMS\KanbanPMS.exe", "--start-hidden"],
                platform="win32",
            )
            self.assertTrue(result["enabled"])
            self.assertIn("KanbanPMS", fake_winreg.values)
            self.assertIn("--start-hidden", fake_winreg.values["KanbanPMS"])

            status = get_start_on_login_status("KanbanPMS", platform="win32")
            self.assertTrue(status["enabled"])

            result = set_start_on_login("KanbanPMS", False, platform="win32")
            self.assertFalse(result["enabled"])
            self.assertNotIn("KanbanPMS", fake_winreg.values)


if __name__ == "__main__":
    unittest.main()
