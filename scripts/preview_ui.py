"""Launch an isolated, populated UI preview or capture its rendered layout.

Examples from the project root::

    .venv/bin/python scripts/preview_ui.py
    .venv/bin/python scripts/preview_ui.py --capture --scale 1.25
    .venv/bin/python scripts/preview_ui.py --capture --screen HDMI-A-1

The preview uses synthetic Release, Maintenance, and Ideas boards and never
loads the user's workspace. Offscreen captures are client renders; a named
screen uses the current desktop compositor and captures the maximized window.
"""
import argparse
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time


RELEASE_COLUMNS = (
    (
        ("Export to CSV", "Export titles, priorities, and due dates for reporting.", "medium", ""),
        ("Keyboard shortcuts", "Document card and board navigation.", "low", ""),
    ),
    (
        ("Fit the 1080p layout", "Keep five columns legible at default scale.", "high", "2026-12-04"),
        ("Review installer", "Verify launch and desktop integration.", "medium", "2026-12-07"),
    ),
    (
        ("Check card wrapping", "Test long task titles and inline Markdown at 125%.", "high", "2026-12-05"),
        ("Update help", "Show how Detailed and Compact views work.", "medium", ""),
    ),
    (
        ("Test board import", "Check notes, due dates, and image references.", "medium", "2026-12-08"),
        ("Clean old logs", "Keep logs needed for support.", "low", ""),
    ),
    (
        ("Rotate backups", "Keep recent archives in the backup folder.", "high", ""),
        ("Update version", "Record the release revision.", "low", ""),
    ),
)
MAINTENANCE_COLUMNS = (
    (
        ("Startup timing", "Measure workspace startup on the same fixture.", "medium", ""),
        ("Translations", "Update toolbar and status labels.", "low", ""),
        ("Settings layout", "Check focus and scroll behavior.", "low", ""),
    ),
    (
        ("Backup logs", "Confirm the archive contains the last save.", "high", "2026-12-06"),
        ("Log cleanup", "Remove obsolete log files.", "medium", ""),
    ),
    (("Test import", "Reopen a board containing local images.", "medium", "2026-12-09"),),
    (("Installer", "Review install and upgrade steps.", "medium", "2026-12-08"),),
    (
        ("Fix wrapping", "Fit long names without clipping controls.", "high", ""),
        ("Update help", "Record the new display controls.", "low", ""),
    ),
)
IDEAS_COLUMNS = (
    (("Explore templates", "", "", ""),),
    (("Review category labels", "", "", ""),),
    (("Sketch saved filters", "", "", ""),),
    (),
    (("Collect feedback", "", "", ""),),
)
BOARD_SPECS = (
    ("Release", "detailed", RELEASE_COLUMNS),
    ("Maintenance", "compact", MAINTENANCE_COLUMNS),
    ("Ideas", "detailed", IDEAS_COLUMNS),
)
COLUMN_NAMES = ("Backlog", "To Do", "In Progress", "Review", "Done")
COLUMN_TYPES = ("backlog", "todo", "in_progress", "review", "done")


def write_preview_workspace(data_dir):
    """Write small deterministic board fixtures into the disposable workspace."""
    from common.common import SCHEMA_VERSION

    data_dir.mkdir(parents=True, exist_ok=True)
    for board_index, (name, _density, card_columns) in enumerate(BOARD_SPECS):
        columns = []
        for column_index, (column_name, column_type, cards) in enumerate(
            zip(COLUMN_NAMES, COLUMN_TYPES, card_columns)
        ):
            tasks = []
            for task_index, (title, notes, priority, due) in enumerate(cards):
                tasks.append({
                    "task_id": f"preview-{board_index}-{column_index}-{task_index}",
                    "text": f"{title}\n\n{notes}" if notes else title,
                    "priority": priority,
                    "due": due,
                    "position": task_index,
                })
            columns.append({
                "column_id": f"col-{column_index}",
                "column_name": column_name,
                "column_type": column_type,
                "position": column_index,
                "tasks": tasks,
            })
        payload = {
            "schema_version": SCHEMA_VERSION,
            "board_id": f"preview-{board_index}",
            "board_name": name,
            "index": board_index,
            "columns": columns,
        }
        (data_dir / f"preview-{board_index}.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )


def _board_geometry(board):
    viewport = board.body_container.viewport()
    visible_columns = []
    fully_visible_columns = []
    columns = []
    for index, column in enumerate(board.columns):
        origin = column.mapTo(viewport, column.rect().topLeft())
        rect = column.rect().translated(origin)
        is_visible = column.isVisible() and viewport.rect().intersects(rect)
        columns.append({
            "index": index,
            "name": column.title,
            "width": column.width(),
            "visible": is_visible,
        })
        if is_visible:
            visible_columns.append(index)
            if rect.left() >= 0 and rect.right() < viewport.width():
                fully_visible_columns.append(index)
    summary = board.title_bar.plain_summary
    return {
        "name": board.title,
        "expanded": board.isExpanded(),
        "hydrated": board.isHydrated(),
        "density": board.cardDensity(),
        "viewport_width": viewport.width(),
        "visible_column_indices": visible_columns,
        "visible_column_count": len(visible_columns),
        "fully_visible_column_count": len(fully_visible_columns),
        "horizontal_scroll_max": board.body_container.horizontalScrollBar().maximum(),
        "columns": columns,
        "summary": {"text": summary.text()} if not summary.isHidden() else {},
    }


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from common.appearance import DEFAULT_THEME, THEME_OPTIONS, normalizeTheme
    from ui.const import DEFAULT_STYLE_PRESET, STYLE_PRESET_LABELS, getStylePresetOptions

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true", help="save PNG and geometry JSON")
    parser.add_argument("--scale", type=float, choices=(1.0, 1.25), default=1.0)
    parser.add_argument("--client-width", type=int)
    parser.add_argument("--client-height", type=int)
    parser.add_argument("--open-compact-card", action="store_true", help="expand a short Maintenance card")
    parser.add_argument("--both-detailed", action="store_true", help="show both expanded boards in Detailed mode")
    parser.add_argument("--theme", type=normalizeTheme, choices=THEME_OPTIONS, default=DEFAULT_THEME,
                        help="palette used in the preview")
    parser.add_argument("--style-preset", default=DEFAULT_STYLE_PRESET, choices=getStylePresetOptions())
    parser.add_argument("--large-text", action="store_true", help="set UI and card scale to 120%%")
    parser.add_argument(
        "--screen",
        metavar="NAME",
        help="run on and maximize to the named live desktop screen; combine with --capture to save it",
    )
    args = parser.parse_args()
    if any(value is not None and value <= 0 for value in (args.client_width, args.client_height)):
        parser.error("Client dimensions must be positive")
    if args.both_detailed and args.open_compact_card:
        parser.error("--open-compact-card requires a Compact board")
    if args.screen and (args.client_width or args.client_height):
        parser.error("--screen cannot be combined with explicit client dimensions")

    state = Path(tempfile.mkdtemp(prefix="kanbanpms-layout-"))
    os.environ["XDG_CONFIG_HOME"] = str(state / "xdg-config")
    os.environ["XDG_DATA_HOME"] = str(state / "xdg-data")
    if not args.screen:
        os.environ["QT_SCALE_FACTOR"] = str(args.scale)
        if args.capture:
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
    elif os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen":
        parser.error("--screen requires the current live desktop Qt platform")

    category = "Work"
    data_dir = state / "data" / category
    write_preview_workspace(data_dir)
    sys.argv = [
        str(root / "main.py"), "--app-dir", str(state / "config"),
        "--data-dir", str(state / "data"), "--backup-dir", str(state / "backups"),
    ]
    module = runpy.run_path(str(root / "main.py"), run_name="preview_module")
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QLabel

    qapp = module["initApplication"]()
    if args.screen:
        screens = {screen.name(): screen for screen in qapp.screens()}
        screen = screens.get(args.screen)
        if screen is None:
            parser.error(
                f"Screen {args.screen!r} was not found; available screens: {', '.join(screens)}"
            )
    else:
        screen = qapp.primaryScreen()

    module["GApp"].setTheme(args.theme)
    module["GApp"].setStylePreset(args.style_preset)
    module["GApp"].getConfig().setCategories([category, "Personal", "Archived"])
    if args.large_text:
        module["GApp"].setUiFontScale(1.2)
        module["GApp"].setCardFontScale(1.2)
    window = module["MainWindow"](parent=None, app=module["GApp"])
    window._suppress_onboarding_tour = True
    if args.screen:
        window.winId()
        window.windowHandle().setScreen(screen)
        window.move(screen.availableGeometry().topLeft())
    else:
        window.resize(args.client_width or int(1888 / args.scale), args.client_height or int(960 / args.scale))
    window.setWindowTitle(f"KanbanPMS — {STYLE_PRESET_LABELS[args.style_preset]} layout preview")
    window.showMaximized() if args.screen else window.show()
    window.btns_category.selectAndEmit(category)

    print(state, flush=True)
    poller = QTimer(window)
    poller.setInterval(100)
    started_at = time.monotonic()
    setup_started = False

    def capture_preview():
        poller.stop()
        if args.capture:
            pixmap = window.grab()
            pixmap.save(str(state / "window.png"))
            panel = window.right_panels.get(category)
            board_manager = getattr(panel, "bui_man", None)
            boards = list(getattr(board_manager, "boards", []))
            actual_screen = window.windowHandle().screen()
            screen_geometry = actual_screen.geometry().getRect() if actual_screen is not None else None
            available_geometry = actual_screen.availableGeometry().getRect() if actual_screen is not None else None
            client_width = window.width()
            expected_columns = 5 if client_width >= 1850 else 4 if client_width >= 1450 else 3
            board_geometry = [_board_geometry(board) for board in boards]
            stack_viewport = panel.scroll_area.viewport()
            for board, board_data in zip(boards, board_geometry):
                header = board.title_bar
                origin = stack_viewport.mapFrom(window, header.mapTo(window, header.rect().topLeft()))
                board_data["header_in_first_view"] = stack_viewport.rect().contains(
                    header.rect().translated(origin)
                )
            from PyQt5.QtCore import QPoint
            if boards:
                board_geometry[0]["sample_plain_card_height"] = boards[0].columns[0].getTasksWidgets()[0].height()
            for board, board_data in zip(boards, board_geometry):
                board_data["header_client_y"] = board.title_bar.mapTo(window, QPoint()).y()
                board_data["expected_visible_columns"] = expected_columns
                board_data["column_fit_matches_target"] = (
                    not board_data["expanded"]
                    or board_data["fully_visible_column_count"] == expected_columns
                )
            (state / "geometry.json").write_text(json.dumps({
                "theme": args.theme,
                "style_preset": args.style_preset,
                "scale_source": (
                    "live desktop with QT_SCALE_FACTOR override"
                    if args.screen and os.environ.get("QT_SCALE_FACTOR")
                    else "live desktop" if args.screen else args.scale
                ),
                "qt_scale_factor_override": os.environ.get("QT_SCALE_FACTOR"),
                "open_compact_card": args.open_compact_card,
                "large_text": args.large_text,
                "requested_screen": args.screen,
                "screen_name": actual_screen.name() if actual_screen is not None else None,
                "window_frame_geometry": window.frameGeometry().getRect(),
                "screen_geometry": screen_geometry,
                "available_geometry": available_geometry,
                "window_logical_size": [window.width(), window.height()],
                "device_pixel_ratio": pixmap.devicePixelRatio(),
                "capture_pixel_size": [pixmap.width(), pixmap.height()],
                "expected_visible_columns": expected_columns,
                "boards": board_geometry,
                "note": (
                    "Live client capture. Actual screen placement is controlled by the compositor."
                    if args.screen else "Offscreen client rendering; desktop decorations are not captured."
                ),
            }, indent=2), encoding="utf-8")
        print("PREVIEW_READY", state, flush=True)
        if args.capture:
            window.close()
            qapp.quit()

    def configure_when_ready():
        nonlocal setup_started
        if time.monotonic() - started_at > 60:
            poller.stop()
            print("Preview timed out waiting for synthetic boards", file=sys.stderr, flush=True)
            qapp.exit(1)
            return
        panel = window.right_panels.get(category)
        manager = getattr(panel, "bui_man", None)
        boards = list(getattr(manager, "boards", []))
        if len(boards) != len(BOARD_SPECS):
            return
        if not setup_started:
            setup_started = True
            boards[0].setCardDensity("detailed")
            boards[1].setCardDensity("detailed" if args.both_detailed else "compact")
            boards[0].showColumns()
            boards[1].showColumns()
            boards[2].requestHydration(reason="preview summary", explicit=True)
            boards[2].hideColumns()
        if not all(board.isHydrated() for board in boards):
            if time.monotonic() - started_at > 60:
                poller.stop()
                print("Preview timed out waiting for board hydration", flush=True)
                qapp.quit()
            return
        boards[0].showColumns()
        boards[1].showColumns()
        boards[2].hideColumns()
        for board, (_name, density, _cards) in zip(boards, BOARD_SPECS):
            board.setCardDensity("detailed" if args.both_detailed else density)
        poller.stop()
        # Let queued card-height and scroll geometry updates reach the viewport.
        if args.open_compact_card:
            boards[1].columns[1].getTasksWidgets()[0].setCompactExpanded(True)
        QTimer.singleShot(150, capture_preview)

    poller.timeout.connect(configure_when_ready)
    poller.start()
    return qapp.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
