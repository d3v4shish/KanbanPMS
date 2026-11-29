# KanbanPMS

KanbanPMS is a production PyQt5 desktop Kanban board app with local JSON storage.
It is designed for personal project tracking where the user owns the workspace
files, backups, settings, and logs.

The public release is source-only. Build outputs and packaged binaries are not
committed to this repository.

## Features

- Multi-category Kanban workspaces with collapsible boards.
- Custom columns, card priorities, due-date filters, search, and board sorting.
- Board archive/restore and cross-category board moves.
- Markdown card editing with inline image asset management.
- Import/export for boards and categories, including referenced managed images.
- Scheduled and shutdown backups.
- Settings UI for workspace, backup, appearance, tray, and startup behavior.
- Startup tour for new users, replayable from Help > Start Tour.
- Local logging for diagnostics.

## Privacy And Storage

KanbanPMS is a local-first desktop app:

- No telemetry is sent by the app.
- Board data is stored as JSON files on the local machine.
- Managed card images are stored under the app data root.
- Backups are ZIP files written to the configured backup directory.
- Settings are stored in the app config file and can be changed from the GUI.
- Logs are written under the app config root.

Fresh installs use platform-native per-user config and data directories. Existing
legacy installs under `~/Documents/KanbanPMS` are reused automatically when app
state already exists there.

## Install From Source

Python 3.11 or newer is recommended.

Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

macOS/Linux:

```bash
./scripts/setup.sh
.venv/bin/python main.py
```

For headless test runs, set `QT_QPA_PLATFORM=offscreen`.

## Keyboard Navigation

- `Ctrl+N`: add board.
- `Ctrl+Shift+N`: add card to the first available board.
- `Ctrl+F`: focus search.
- `Ctrl+,`: open settings.
- `Ctrl+Alt+V`: toggle Vim Navigation Mode.
- In Vim Navigation Mode, `j`/`k` select boards, `gg` jumps to the first board,
  `G` jumps to the last board, `zc`/`zo` collapse or expand the selected board,
  and `f` opens visible hint labels for focusable controls.
- `Ctrl+Alt+Down` / `Ctrl+Alt+Up`: expand or collapse the selected board.
- `Ctrl+Shift+Alt+Down` / `Ctrl+Shift+Alt+Up`: expand or collapse all boards.

## Tests

```bash
.venv/bin/python -m compileall main.py common ui tests
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest
```

## Build A Local Bundle

The repository keeps packaging scripts, but generated artifacts stay out of git.

```bash
./scripts/setup.sh
.venv/bin/python scripts/build_pyqt_bundle.py
```

PyInstaller output is written under `dist/pyqt/<platform>/`.

On Debian/Ubuntu, build a locally installable package with:

```bash
./scripts/setup.sh
.venv/bin/python scripts/build_linux_installer.py
sudo dpkg -i dist/linux/kanbanpms_*.deb
```

The package installs the `kanbanpms` command and a desktop launcher.

On Windows, an installer can be built after the PyInstaller bundle is available:

```powershell
python -m pip install -r requirements.txt -r requirements-build.txt
python scripts/build_windows_installer.py
```

Inno Setup 6 must be installed and available on `PATH`, or discoverable through
`INNO_SETUP_DIR` / `INNO_SETUP_HOME`.

## Repository Layout

- `main.py`: PyQt app entry point.
- `common/`: config, persistence, locking, logging, import/export, backups.
- `ui/`: PyQt widgets, dialogs, styles, onboarding, and keyboard navigation.
- `tests/`: unit and Qt widget tests.
- `scripts/`: local bundle and installer helpers.
- `docs/`: architecture and release notes.

## License

KanbanPMS is released under the MIT License. See `LICENSE`.

## 1080p UI redesign

Development continues on `ui/1080p-revamp` from committed baseline `ffdaf87`.
The board workflow and full inline Markdown remain. See [PROJECT.md](PROJECT.md)
for scope, [BUILD.md](BUILD.md) for reproducible setup and populated previews,
and [TODO.md](TODO.md) for outstanding visual acceptance and release work.
This branch is not yet a qualified production release.
