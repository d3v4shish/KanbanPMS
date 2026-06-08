from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

from generate_app_icon import generate_assets


APP_NAME = "KanbanPMS"


def _platform_tag() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def _build_arguments(project_root: Path, dist_root: Path, work_root: Path, spec_root: Path) -> list[str]:
    data_arg = f"{project_root / 'ui' / 'assets'}{os.pathsep}ui/assets"
    arguments = [
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        APP_NAME,
        "--distpath",
        str(dist_root),
        "--workpath",
        str(work_root),
        "--specpath",
        str(spec_root),
        "--add-data",
        data_arg,
        "--hidden-import",
        "markdown",
        "--hidden-import",
        "PyQt5.QtSvg",
        "--hidden-import",
        "PyQt5.sip",
        "--collect-submodules",
        "markdown",
        str(project_root / "main.py"),
    ]
    icon_path = project_root / "ui" / "assets" / "app_icon" / "kanbanpms.ico"
    if sys.platform.startswith("win") and icon_path.exists():
        arguments.extend(["--icon", str(icon_path)])
    if sys.platform == "darwin":
        arguments.extend(["--osx-bundle-identifier", "com.kanbanpms.app"])
    return arguments


def build_bundle(output_root: str = "dist/pyqt") -> Path:
    try:
        from PyInstaller.__main__ import run as pyinstaller_run
    except ImportError:
        raise RuntimeError(
            "PyInstaller is not installed. Install build dependencies with "
            "`python -m pip install -r requirements.txt -r requirements-build.txt`."
        )

    project_root = Path(__file__).resolve().parents[1]
    generate_assets(project_root=project_root)
    platform_tag = _platform_tag()
    dist_root = (project_root / output_root / platform_tag).resolve()
    work_root = (project_root / "build" / "pyqt" / platform_tag).resolve()
    spec_root = (project_root / "build" / "pyqt-spec").resolve()

    if dist_root.exists():
        shutil.rmtree(dist_root)
    work_root.mkdir(parents=True, exist_ok=True)
    spec_root.mkdir(parents=True, exist_ok=True)

    pyinstaller_run(_build_arguments(project_root, dist_root, work_root, spec_root))
    return dist_root


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a bundled PyQt desktop artifact with PyInstaller.")
    parser.add_argument(
        "--output-root",
        default="dist/pyqt",
        help="Root directory for built artifacts. Defaults to dist/pyqt.",
    )
    args = parser.parse_args()

    try:
        dist_root = build_bundle(output_root=args.output_root)
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(str(dist_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
