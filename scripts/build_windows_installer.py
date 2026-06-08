from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from build_pyqt_bundle import APP_NAME, build_bundle
from generate_app_icon import generate_assets


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.globals import APP_VERSION


TEMPLATE_DIR = Path(__file__).resolve().parent / "windows_installer"
INSTALLER_NAME = f"{APP_NAME}-Setup-{APP_VERSION}.exe"
APP_EXECUTABLE_NAME = f"{APP_NAME}.exe"
APP_ID = APP_NAME
ISCC_ENV_VARS = ("INNO_SETUP_DIR", "INNO_SETUP_HOME")


def _read_template(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _render_template(path: Path, replacements: dict[str, str]) -> str:
    rendered = _read_template(path)
    for key, value in replacements.items():
        rendered = rendered.replace(key, value)
    return rendered


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\r\n")


def _windows_path(path: Path) -> str:
    return str(path.resolve())


def _resolve_iscc_path() -> str:
    executable = shutil.which("iscc.exe") or shutil.which("iscc")
    if executable:
        return os.path.abspath(executable)

    candidates: list[Path] = []
    for env_name in ISCC_ENV_VARS:
        base = str(os.environ.get(env_name, "") or "").strip()
        if base:
            candidates.append(Path(base) / "ISCC.exe")

    for env_name in ("ProgramFiles(x86)", "ProgramFiles"):
        base = str(os.environ.get(env_name, "") or "").strip()
        if base:
            candidates.append(Path(base) / "Inno Setup 6" / "ISCC.exe")

    for candidate in candidates:
        if candidate.is_file():
            return _windows_path(candidate)
    return ""


def _build_replacements(project_root: Path, bundle_dir: Path, installer_root: Path) -> dict[str, str]:
    icon_path = project_root / "ui" / "assets" / "app_icon" / "kanbanpms.ico"
    output_path = installer_root / INSTALLER_NAME
    return {
        "__APP_ID__": APP_ID,
        "__APP_NAME__": APP_NAME,
        "__APP_VERSION__": APP_VERSION,
        "__APP_EXE_NAME__": APP_EXECUTABLE_NAME,
        "__BUNDLE_SOURCE_ROOT__": _windows_path(bundle_dir),
        "__OUTPUT_DIR__": _windows_path(installer_root),
        "__OUTPUT_BASENAME__": output_path.stem,
        "__SETUP_ICON_FILE__": _windows_path(icon_path),
    }


def _write_iss_script(staging_root: Path, replacements: dict[str, str]) -> Path:
    script_path = staging_root / "kanbanpms-installer.iss"
    template_path = TEMPLATE_DIR / "installer.iss.tmpl"
    _write_text(script_path, _render_template(template_path, replacements))
    return script_path


def _run_iscc(iscc_path: str, script_path: Path) -> None:
    result = subprocess.run(
        [iscc_path, "/Qp", str(script_path)],
        cwd=str(script_path.parent),
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return

    parts = [
        f"Inno Setup compilation failed with exit code {result.returncode}.",
    ]
    if result.stdout.strip():
        parts.append(result.stdout.strip())
    if result.stderr.strip():
        parts.append(result.stderr.strip())
    raise RuntimeError("\n".join(parts))


def build_windows_installer(output_root: str = "dist/installer", skip_bundle: bool = False) -> Path:
    if not sys.platform.startswith("win"):
        raise RuntimeError("Windows installer builds are only supported on Windows hosts.")

    iscc_path = _resolve_iscc_path()
    if not iscc_path:
        raise RuntimeError(
            "Inno Setup compiler `ISCC.exe` was not found. Install Inno Setup 6 and provide `ISCC.exe` on PATH, "
            "or set `INNO_SETUP_DIR` / `INNO_SETUP_HOME`."
        )

    generate_assets(project_root=PROJECT_ROOT)

    if skip_bundle:
        dist_root = (PROJECT_ROOT / "dist" / "pyqt" / "windows").resolve()
    else:
        dist_root = build_bundle(output_root="dist/pyqt")

    bundle_dir = dist_root / APP_NAME
    executable_path = bundle_dir / APP_EXECUTABLE_NAME
    if not executable_path.exists():
        raise RuntimeError(f"Missing bundled executable: {executable_path}")

    installer_root = (PROJECT_ROOT / output_root / "windows").resolve()
    staging_root = (PROJECT_ROOT / "build" / "installer-staging" / "windows").resolve()

    if staging_root.exists():
        shutil.rmtree(staging_root)
    installer_root.mkdir(parents=True, exist_ok=True)

    target_path = installer_root / INSTALLER_NAME
    if target_path.exists():
        target_path.unlink()

    replacements = _build_replacements(PROJECT_ROOT, bundle_dir, installer_root)
    script_path = _write_iss_script(staging_root, replacements)
    _run_iscc(iscc_path, script_path)

    if not target_path.exists():
        raise RuntimeError(f"Inno Setup did not create the installer at {target_path}")
    return target_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a Windows installer for the PyQt app with Inno Setup.")
    parser.add_argument(
        "--output-root",
        default="dist/installer",
        help="Root directory for installer artifacts. Defaults to dist/installer.",
    )
    parser.add_argument(
        "--skip-bundle",
        action="store_true",
        help="Reuse the current dist/pyqt/windows bundle instead of rebuilding it first.",
    )
    args = parser.parse_args()

    try:
        installer_path = build_windows_installer(
            output_root=args.output_root,
            skip_bundle=args.skip_bundle,
        )
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(str(installer_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
