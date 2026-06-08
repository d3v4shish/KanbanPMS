import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_windows_installer as installer_build


class WindowsInstallerBuildTests(unittest.TestCase):
    def test_resolve_iscc_path_prefers_path_lookup(self):
        expected = os.path.abspath(r"C:\Inno Setup 6\ISCC.exe")
        with patch.object(installer_build.shutil, "which", return_value=expected):
            self.assertEqual(installer_build._resolve_iscc_path(), expected)

    def test_resolve_iscc_path_falls_back_to_program_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            program_files = Path(temp_dir)
            iscc_path = program_files / "Inno Setup 6" / "ISCC.exe"
            iscc_path.parent.mkdir(parents=True, exist_ok=True)
            iscc_path.write_text("", encoding="utf-8")

            with patch.object(installer_build.shutil, "which", return_value=None), patch.dict(
                installer_build.os.environ,
                {
                    "ProgramFiles(x86)": str(program_files),
                    "ProgramFiles": "",
                    "INNO_SETUP_DIR": "",
                    "INNO_SETUP_HOME": "",
                },
                clear=False,
            ):
                self.assertEqual(installer_build._resolve_iscc_path(), str(iscc_path.resolve()))

    def test_rendered_script_uses_inno_scope_dialog_and_cleanup_prompt(self):
        bundle_dir = PROJECT_ROOT / "dist" / "pyqt" / "windows" / installer_build.APP_NAME
        installer_root = PROJECT_ROOT / "dist" / "installer" / "windows"
        replacements = installer_build._build_replacements(PROJECT_ROOT, bundle_dir, installer_root)

        rendered = installer_build._render_template(
            installer_build.TEMPLATE_DIR / "installer.iss.tmpl",
            replacements,
        )

        self.assertIn("PrivilegesRequiredOverridesAllowed=dialog", rendered)
        self.assertIn("DefaultDirName={code:GetDefaultInstallDir}", rendered)
        self.assertIn("Source: ", rendered)
        self.assertIn("Remove application data, config, logs, and backups too?", rendered)
        self.assertIn("RegDeleteValue(HKCU, 'Software\\Microsoft\\Windows\\CurrentVersion\\Run'", rendered)
        self.assertIn("Uninstall the current-user version before installing for all users.", rendered)
        self.assertIn("Use the existing folder for the upgrade or uninstall the old version first.", rendered)

    def test_build_windows_installer_fails_cleanly_when_iscc_is_missing(self):
        with patch.object(installer_build.sys, "platform", "win32"), patch.object(
            installer_build, "_resolve_iscc_path", return_value=""
        ):
            with self.assertRaises(RuntimeError) as exc:
                installer_build.build_windows_installer(skip_bundle=True)

        self.assertIn("Inno Setup compiler `ISCC.exe` was not found", str(exc.exception))


if __name__ == "__main__":
    unittest.main()
