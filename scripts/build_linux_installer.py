from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from build_pyqt_bundle import APP_NAME, build_bundle


PACKAGE_NAME = "kanbanpms"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _app_version(project_root: Path) -> str:
    source = (project_root / "common" / "globals.py").read_text(encoding="utf-8")
    match = re.search(r'^APP_VERSION\s*=\s*["\']([^"\']+)["\']', source, re.MULTILINE)
    if not match:
        raise RuntimeError("Unable to determine APP_VERSION from common/globals.py")
    return match.group(1)


def _architecture() -> str:
    result = subprocess.run(
        ["dpkg", "--print-architecture"], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def _write_text(path: Path, content: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if mode is not None:
        path.chmod(mode)


def build_installer(output_root: str = "dist/linux") -> Path:
    project_root = _project_root()
    version = _app_version(project_root)
    architecture = _architecture()
    package_root = (project_root / output_root / "package-root").resolve()
    output_dir = (project_root / output_root).resolve()
    bundle_root = build_bundle(output_root=f"{output_root}/pyqt")
    bundle_dir = bundle_root / APP_NAME
    executable = bundle_dir / APP_NAME
    if not executable.is_file():
        raise RuntimeError(f"PyInstaller bundle executable is missing: {executable}")

    if package_root.exists():
        shutil.rmtree(package_root)
    install_dir = package_root / "opt" / APP_NAME / APP_NAME
    install_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(bundle_dir, install_dir)

    _write_text(
        package_root / "DEBIAN" / "control",
        "\n".join(
            (
                f"Package: {PACKAGE_NAME}",
                f"Version: {version}",
                "Section: utils",
                "Priority: optional",
                f"Architecture: {architecture}",
                "Depends: libegl1, libgl1, libxkbcommon0",
                "Maintainer: KanbanPMS",
                "Description: Local-first Kanban productivity manager",
                " A desktop Kanban board with local storage and backups.",
                "",
            )
        ),
    )
    _write_text(
        package_root / "usr" / "bin" / PACKAGE_NAME,
        f'#!/bin/sh\nexec /opt/{APP_NAME}/{APP_NAME}/{APP_NAME} "$@"\n',
        mode=0o755,
    )
    _write_text(
        package_root / "usr" / "share" / "applications" / f"{PACKAGE_NAME}.desktop",
        "\n".join(
            (
                "[Desktop Entry]",
                "Version=1.0",
                "Type=Application",
                "Name=KanbanPMS",
                "Comment=Local-first Kanban productivity manager",
                f"Exec={PACKAGE_NAME}",
                "Icon=kanbanpms",
                "Terminal=false",
                "Categories=Office;ProjectManagement;",
                "StartupWMClass=KanbanPMS",
                "",
            )
        ),
    )
    icon_source = project_root / "ui" / "assets" / "app_icon" / "kanbanpms.png"
    if not icon_source.is_file():
        raise RuntimeError(f"Application icon is missing: {icon_source}")
    icon_target = package_root / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps" / "kanbanpms.png"
    icon_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(icon_source, icon_target)

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{PACKAGE_NAME}_{version}_{architecture}.deb"
    if output_path.exists():
        output_path.unlink()
    subprocess.run(
        ["dpkg-deb", "--build", "--root-owner-group", str(package_root), str(output_path)],
        check=True,
    )
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a native Debian installer for KanbanPMS.")
    parser.add_argument(
        "--output-root",
        default="dist/linux",
        help="Output directory relative to the project root. Defaults to dist/linux.",
    )
    args = parser.parse_args()
    try:
        print(build_installer(args.output_root))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
