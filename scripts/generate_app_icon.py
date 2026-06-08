from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from PyQt5.QtCore import QByteArray, Qt
from PyQt5.QtGui import QGuiApplication, QImage, QPainter
from PyQt5.QtSvg import QSvgRenderer


APP_ICON_NAME = "kanbanpms"
APP_ICON_SIZE = 256


def _project_root(project_root: Path | None = None) -> Path:
    return (project_root or Path(__file__).resolve().parents[1]).resolve()


def _icon_dir(project_root: Path) -> Path:
    return project_root / "ui" / "assets" / "app_icon"


def _ensure_qt_application() -> QGuiApplication | None:
    existing = QGuiApplication.instance()
    if existing is not None:
        return None
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QGuiApplication([])


def _render_svg(source_path: Path, target_path: Path, size: int) -> None:
    svg_markup = source_path.read_text(encoding="utf-8")
    renderer = QSvgRenderer(QByteArray(svg_markup.encode("utf-8")))
    if not renderer.isValid():
        raise RuntimeError(f"Invalid SVG icon source: {source_path}")

    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()

    if not image.save(str(target_path)):
        raise RuntimeError(f"Unable to write icon asset: {target_path}")


def generate_assets(project_root: Path | None = None, force: bool = False) -> dict[str, Path]:
    root = _project_root(project_root)
    icon_dir = _icon_dir(root)
    source_svg = icon_dir / f"{APP_ICON_NAME}.svg"
    output_png = icon_dir / f"{APP_ICON_NAME}.png"
    output_ico = icon_dir / f"{APP_ICON_NAME}.ico"

    if not source_svg.exists():
        raise FileNotFoundError(f"Missing SVG icon source: {source_svg}")

    app = _ensure_qt_application()
    try:
        for target in (output_png, output_ico):
            if force or not target.exists() or target.stat().st_mtime < source_svg.stat().st_mtime:
                _render_svg(source_svg, target, APP_ICON_SIZE)
    finally:
        if app is not None:
            app.quit()

    return {
        "svg": source_svg,
        "png": output_png,
        "ico": output_ico,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render the application SVG icon to PNG and ICO assets.")
    parser.add_argument("--force", action="store_true", help="Regenerate icon assets even when they are up to date.")
    args = parser.parse_args()

    try:
        assets = generate_assets(force=args.force)
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for path in assets.values():
        print(str(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
