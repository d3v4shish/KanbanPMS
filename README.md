# KanbanPMS

KanbanPMS is a production PyQt5 desktop Kanban board app with local JSON storage.
It is designed for personal project tracking where the user owns the workspace
files, backups, settings, and logs.

The public release is source-only. Build outputs and packaged binaries are not
committed to this repository.

## Features

- Multi-category Kanban workspaces with collapsible boards and per-board card density.
- Compact rows show the title, priority, and due date. Use the disclosure control
  to read the full card inline and the trailing menu for Edit or Delete.
  Detailed boards show complete Markdown by default. Rendered cards use
  color by heading level, labeled callouts (such as `> [!NOTE]`), fenced
  code panels, and tinted table headers. Checklist items show an empty or checked box.
  Headings share one slightly larger size, with indentation, arrows, and
  soft section tints. Checklist text uses a smaller monospace font.
  The viewer shows Markdown heading and unordered list markers. A standalone
  `[ ] task` or `[x] task` line works alongside standard Markdown checklist items.
  In the rich editor and writable card viewer, click a heading checkbox to
  check or clear its own tasks up to the next Markdown heading. A dash marks
  a mix of checked and unchecked tasks under that heading. You can also toggle tasks individually
  or press Space on a focused checkbox. Undo restores the previous selection.
- Drag a card by its rendered body or Compact summary to reorder it or move it
  to another column on the same board. Hold **Shift** while dragging over
  rendered text to select it for copying. **Move to column…** in the card
  menu also moves a card within its board. Undo reverses moves and deletions.
- Choose **Classic GTK** or **Bento** under **Style → Layout Preset**.
  New profiles and profiles using a retired preset open in Classic GTK.
  Choose **Terracotta**, **Cool Gray**, **Black**, or **Blueprint** under
  **Style → Theme** or in Settings. Terracotta is the default.
- Older themes migrate on startup. Paper and Linen become Terracotta, the
  Classic GTK theme becomes Cool Gray, Matte and Ash become Black, and Harbor
  and Spruce become Blueprint.
- Custom columns, card priorities, due-date filters, search, and board sorting.
- Use **Jump to board** to find a board in the active category. The toolbar
  displays the current board’s name when its header scrolls away. The category
  selector appears in the toolbar when the sidebar is hidden.
- Use **Columns** in a board header to jump to a column when the board scrolls.
  Search shows matching card counts, including on collapsed boards. Matching
  boards retain their column order, and each column shows its matches and total.
- Cards in a Done-type column show their original due date without an urgency
  highlight. **Overdue**, **Today**, and **Upcoming** show deadlines for open work.
  The editor has **Today** and **Clear date** shortcuts. Open cards show
  **Today** or **Overdue** directly on the card when applicable.
- In Classic GTK and Bento, create boards and filter above the stack. Save, backup, and
  undo feedback appears below it. **Add Card** opens the inline editor in the first
  column. Use **Add card here** in another column’s menu to add directly to it.
  The toolbar offers **Clear search**, **Clear filters**, or **Clear all** according
  to what is active. Clearing returns focus to the search field.
  Filters take effect on the edited card when you click **Done**.
- Board archive/restore and cross-category board moves.
- Open a card with **⋯ → Edit card** or double-click the card text. If the board
  is still loading, the editor opens as soon as the card is ready.
  Edit formatted text inline in Classic GTK and Bento. Use **Format** for
  headings, emphasis, lists, and links. In rich text, typing a Markdown
  prefix followed by a space creates a heading, list, quote, or checklist
  item. Closing bold, italic, or inline code markers formats that span.
  **⋯** contains Markdown source,
  preview, and image actions. Open **Card details** to edit priority, due
  date, or archive status.
  Cards with markup that cannot be preserved in formatted mode open in Source.
  Rich text paste keeps common Markdown formatting and image paste uses managed assets.
- Click a rendered web or email link to open it. Drag a card to move it, or
  hold Shift while dragging across text to select it.
- Import/export for boards and categories, including referenced managed images.
  Imports and boards created from templates save as independent copies.
  Saving a template under an existing name offers replacement or a new copy.
- Manual, scheduled, and shutdown backups. Select the backup status in the
  footer to back up now or open the backup folder. KanbanPMS keeps the 20 most recent archives
  with its generated backup names.
- Undo the latest card move or deletion from the category footer or with
  `Ctrl+Z` outside the editor. Undo restores the card by its original column ID.
- Appearance settings show scale as percentages and identify the board heading font.
  Advanced settings keep a JSON draft while you use other tabs. Apply merges
  independent changes. If both versions edit the same setting, choose the
  current value, the draft value, or cancel to keep editing. Closing a changed
  draft offers Apply, Discard, or Keep editing.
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
- `Ctrl+Shift+N` adds a card to the focused column. With focus on a board, it
  uses that board’s first column. With focus elsewhere it uses the selected
  board in Vim mode, then the first board visible in the scroll area.
- `Alt+F`, `Alt+C`, `Alt+V`, `Alt+S`, and `Alt+H` open File, Category,
  View, Style, and Help. Navigate with the arrow keys, select with Enter,
  and dismiss with Escape.
- `Ctrl+F`: focus search.
- `Ctrl+Shift+J` opens **Jump to board**. Type a board name, choose a result
  with the arrow keys, and press Enter to focus its header.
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
