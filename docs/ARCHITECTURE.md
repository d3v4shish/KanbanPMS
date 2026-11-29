# Architecture

## Overview

This repository contains the production PyQt5 app at the repo root.

## Python App

The existing PyQt app remains the primary root project.

- Entry point: `main.py`
- Main window shell: `ui/MainWindow.py`
- Category panel and stacked board panels: `ui/MainWindow.py` + `ui/KanbanApp.py`
- Board, column, and task widgets: `ui/KanbanBoard.py`, `ui/KanbanColumn.py`, `ui/KanbanTask.py`
- Persistence and schema normalization: `common/common.py`
- Import/export bridge: `common/import_export.py`
- Config and workspace resolution: `common/config.py`
- Desktop layout: native OS title bar, menu strip, dense toolbar row, left category sidebar, and stacked collapsible boards in the main workspace
- Desktop integration: Settings exposes close-to-tray and start-on-login; PyQt uses `QSystemTrayIcon`, while `common/autostart.py` writes the platform startup entry
- Keyboard navigation: `ui/KanbanApp.py` owns standard shortcuts, selected-board expand/collapse commands, per-session Vim Navigation Mode, and a Qt overlay for Vimium-style `f` hints over visible selectable/focusable targets; hints route double-click-editable board titles, column titles, and card content to their editors

Data layout for the Python app:

- app/config root: platform-native per-user config root (with legacy `%USERPROFILE%\Documents\KanbanPMS` auto-reused when it already contains existing state)
- board workspace: configurable, defaults to a platform-native per-user data root on fresh installs
- managed assets: `<data_root>/_assets`
- backups: configurable, with a platform-native Documents-based default on fresh installs

Benchmark support:

- `main.py` accepts `--app-dir`, `--data-dir`, and `--backup-dir` runtime overrides for isolated launches
- `main.py` also accepts `--benchmark-category`, `--benchmark-board`, and `--benchmark-out`
- benchmark mode opens the requested category, waits for the target board to hydrate, writes timings, and exits
- Python benchmark payloads now include `workspace_load_ms`, `loaded_category_count`, and `loaded_board_count`
- In the Python path, `workspace_load_ms` means the selected category panel has populated far enough for the target board to appear; the PyQt app does not eagerly load every category at startup
- PyQt board JSON read/parse work runs inside the category `LoadWorker` with a bounded thread pool, then board shells and later hydration are still applied incrementally on the main Qt thread
- PyQt board shell insertion avoids per-board full-list reindex/order refresh during startup; loaded batches apply ordering and visibility state once the queued shell load completes
- PyQt autosave tracks a per-board dirty revision through `SaveCoordinator`; stale save completions cannot clear newer edits, and flush callers wait for the latest dirty revision before destructive operations or backups proceed
- PyQt scheduled backups flush panels on the Qt thread, then create the zip archive on a background worker; backup archives are written through a temporary file and atomically promoted to collision-resistant `.zip` names
- PyQt preview preparation now builds lightweight task metadata first; markdown HTML is rendered lazily with an in-process cache when a preview/full card is actually shown
- PyQt board search and summary paths cache derived task metadata/counts by board revision and filter state so repeated filtering and sort metric refreshes avoid rescanning unchanged payloads
- PyQt bundle builds are now driven by `scripts/build_pyqt_bundle.py`, which first renders the checked-in SVG application icon into PNG/ICO assets before calling PyInstaller
- Windows installer builds are driven by `scripts/build_windows_installer.py`, which renders an Inno Setup script from `scripts/windows_installer/installer.iss.tmpl`, packages the Windows PyInstaller bundle directly into a wizard-style EXE installer, defaults to current-user scope, supports all-users installs when elevated, and prompts on uninstall before deleting user data roots

## Benchmark Pipeline

Benchmark tooling lives under `benchmarks/`.

- `generate_fixture.py` produces deterministic `smoke`, `large_board`, `many_files_2000`, and `many_files_5000` fixtures
- `workspace_seed.py` imports category-export fixtures or writes full multi-category workspaces directly using the shared board schema
- `run_benchmarks.py` launches the PyQt app in benchmark mode and writes summary reports

Benchmark metrics:

- `workspace_load_ms`: startup to the selected workspace/category becoming available
- `window_shown_ms`: process startup to first visible window milestone reported by each app
- `board_ready_ms`: startup to the requested board being available for interaction/rendering
- `loaded_category_count`: categories with at least one board file in the benchmark workspace
- `loaded_board_count`: total board JSON files in the benchmark workspace
Outputs:

- JSON summary: `benchmarks/results/latest.json`
- Markdown summary: `benchmarks/results/latest.md`

Interpretation note:

- The PyQt app loads the selected category panel lazily.
- Many-files scenarios exist to validate that lazy category and board loading remains responsive.

## 1080p redesign (2026-11-29)

The window uses logical Qt viewport dimensions, not physical pixels multiplied
by devicePixelRatio. A resizable category sidebar scrolls independently of the
vertically scrolling board stack. Each board owns its horizontal column scrolling.
Column fitting decides how many minimum-280px columns fit before subtracting
spacing; cards fill the resulting inner column width. Secondary column actions
live in an overflow menu backed by the existing signals and read-only state.
Storage, locking, background loading, saving, and backup boundaries are unchanged.
