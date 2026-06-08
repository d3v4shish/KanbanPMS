# Architecture

## Overview

This repository contains the production PyQt5 app and an experimental Rust/egui prototype:

- the production PyQt5 app at the repo root
- an experimental Rust/egui MVP in `rust_kanban_pms_egui/`

They share the same board/category export contract for import/export and benchmark fixtures, but they use separate runtime workspace directories by default.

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

## Rust egui Prototype

The Rust MVP lives in `rust_kanban_pms_egui/`. It is experimental and is not the production app for this release.

- `src/main.rs`: CLI parsing and eframe startup
- `src/app.rs`: egui shell, category/board selection, board editor, import/export/backup actions, benchmark mode
- `src/model.rs`: board/column/task schema compatible with the Python JSON payloads
- `src/storage.rs`: Rust settings, workspace loading, per-category board file writes, backup copy flow
- `src/import_export.rs`: one-way import from Python exports, export back to the shared envelope, asset path rewriting
- `src/theme.rs`: default matte-theme tokens tuned to stay visually close to the PyQt default theme
- `eframe` is configured to use the `wgpu` renderer explicitly on native startup
- The Rust shell keeps its own branded title strip, then mirrors the Python workspace shape with a menu strip, dense toolbar row, left category sidebar, and stacked collapsible boards instead of the earlier three-pane single-board editor

Rust storage model:

- settings file: `%USERPROFILE%\Documents\KanbanPMS\rust_egui_settings.json`
- workspace root: `%USERPROFILE%\Documents\KanbanPMS\rust_workspace`
- backup root: `%USERPROFILE%\Documents\KanbanPMS\rust_backups`
- categories are filesystem folders
- boards are stored as individual JSON files per category using the same board payload shape as the Python app
- managed assets live under `<workspace_root>/_assets` and use the same `../_assets/<name>` markdown references

Rust MVP behavior:

- left category sidebar with stacked collapsible boards in the main workspace
- board archive/restore and category transfer
- category import/export through the shared JSON contract
- manual workspace backup plus scheduled/shutdown backup snapshots
- per-category board sort modes (`manual`, `todo`, `in progress`, `selected column`) persisted in Rust settings
- sidebar visibility, menu scale, card text scale, and backup interval persisted in Rust settings
- keyboard shortcuts for add board, add card, save all, import, export category, toggle sidebar, settings, search focus, and undo deleted card
- save-selected-board-as-template and create-board-from-template flows rooted under `<workspace_root>/_templates`
- delete confirmations, deleted-card undo banner, and retry-save affordance in the top toolbar
- urgent priority is now accepted in the Rust model and surfaced in the Rust task editor/filter UI
- the Rust style menu and settings window now expose the same theme names and layout preset names as the PyQt app (`matte`, `ash`, `paper`, `harbor`, `terracotta`, `spruce`, `linen`, `blueprint`; `default`, `compact`, `comfortable`, `lined`, `bento`)
- task cards now render lightweight markdown previews with inline managed-image loading, and expanded cards expose managed image insert/paste actions inside the Rust editor
- Rust task cards now support drag/drop movement within and across columns in addition to the existing button/menu move actions
- selected-category lock state is now surfaced in the Rust toolbar/workspace header, and the Rust app includes a read-only lock details window with force-remove and retry-acquire actions
- workspace loading now happens on a background thread so first paint is not blocked on JSON directory scans
- workspace changes now clear the previous UI state immediately, show a reload state, and ignore stale background load/save results using a workspace-generation guard
- board/category persistence is debounced and dispatched to a background save worker instead of writing category files from the egui `update()` loop
- category board files are now scanned first and then parsed in one bounded parallel pass across the whole workspace instead of spawning per-category loader batches
- task preview text, searchable text, due-date parsing, and lightweight markdown render blocks are cached per task so markdown parsing, image-path resolution, and preview text shaping do not repeat every frame
- per-board summary/filter results are cached by workspace revision + filter signature so search and due/priority filtering are not recomputed from scratch every frame
- per-category visible board ordering is cached by filter + sort signature as board indices, so large categories do not re-sort every board or rescan the full board list for each visible card on each frame
- theme application and egui zoom changes are now synchronized only when appearance settings change, instead of reapplying style state on every `update()` call
- the stacked board workspace now uses viewport-based virtualization with remembered board heights, so off-screen boards in very large categories are skipped during egui layout/paint

Current Rust prototype parity gaps:

- no Folder Workflow equivalent
- markdown preview/rendering in Rust is intentionally lightweight and does not replicate the full PyQt HTML/CSS document stack
- Rust blocks writes against active category locks and exposes lock inspection/force-remove controls, but it still uses write-time lock acquisition instead of the PyQt app's long-lived category lock ownership
- no PyQt-style lazy board metadata/detail loading pipeline yet

The Rust app now covers the main daily PyQt workflows and theme/layout surface, but a few Qt-specific behaviors are still simplified in exchange for keeping the egui codepath direct and fast.

## Benchmark Pipeline

Benchmark tooling lives under `benchmarks/`.

- `generate_fixture.py` produces deterministic `smoke`, `large_board`, `many_files_2000`, and `many_files_5000` fixtures
- `workspace_seed.py` imports category-export fixtures or writes full multi-category workspaces directly using the shared board schema
- `run_benchmarks.py` builds the Rust release binary, launches both apps in benchmark mode, and writes summary reports

Benchmark metrics:

- `workspace_load_ms`: startup to the selected workspace/category becoming available
- `window_shown_ms`: process startup to first visible window milestone reported by each app
- `board_ready_ms`: startup to the requested board being available for interaction/rendering
- `loaded_category_count`: categories with at least one board file in the benchmark workspace
- `loaded_board_count`: total board JSON files in the benchmark workspace
- Rust benchmark payloads also include a `profile` object with workspace-load timing plus average/max timings for the egui update loop, background job polling, and board workspace rendering

Outputs:

- JSON summary: `benchmarks/results/latest.json`
- Markdown summary: `benchmarks/results/latest.md`
- Live-workspace comparison report used during optimization: `benchmarks/results/current_pyqt_workspace_threaded/latest.json`
- Rust launch-loop stability report: `benchmarks/results/current_pyqt_workspace_threaded/stability.json`
- Many-files 2000 report: `benchmarks/results/many_files_2000/latest.json`
- Many-files 2000 stability: `benchmarks/results/many_files_2000/stability.json`
- Many-files 5000 report: `benchmarks/results/many_files_5000/latest.json`
- Many-files 5000 stability: `benchmarks/results/many_files_5000/stability.json`

Interpretation note:

- The PyQt app loads the selected category panel lazily.
- The current Rust app still eagerly loads all categories and boards in the workspace, but it now avoids rendering off-screen boards in large categories once load completes.
- The next major Rust performance step is a true metadata-first lazy board detail pipeline so many-files startup is less bursty and more comparable to the PyQt loading strategy.
