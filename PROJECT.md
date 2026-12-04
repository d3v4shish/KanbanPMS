# KanbanPMS

Local-first PyQt5 desktop Kanban app for personal project tracking. Baseline:
`ffdaf8780c7a6e62725a095ac5213cd6e27e3dcb`; redesign branch: `ui/1080p-revamp`.

## Selected contract

Keep independently collapsible boards in one vertical stack. Detailed boards
show full inline Markdown. Compact boards show a task title, priority and due
date, and offer inline expansion for one card at a time. Density is local to the
workspace and board. Loading a board restores density, with its body collapsed.
Use dense native desktop controls with Classic GTK and Bento layout presets.
Classic GTK is the default and replaces retired or unrecognized saved presets.
Span the window with the category commands and status in both layouts. Keep
creation and filters above the workspace and save, backup, and undo below it. Keep Markdown editing inline. Use tinted headers, spacing,
and short shadows to group content, with a stable Compact action
slot that keeps the title and metadata clear.
Terracotta, Cool Gray, Black, and Blueprint are independent of the two layouts.
Terracotta is the default. Older theme preferences migrate to the closest
supported palette.
At 1920×1080 physical resolution support 100% and
125% desktop scaling, including panels and decorations. Default-size viewports
must fit five columns at 100% and four at 125%; additional columns scroll within
their board. Vertical scrolling belongs to the board stack. No task schema,
storage, or CLI changes; the uncommitted attention-system prototype is excluded.

## Implementation and verification

Workspace commands follow the active category. Keyboard card creation honors
the focused column, focused board, Vim board selection, and scroll position.
Rendered HTTP, HTTPS, and email links open via the desktop. Settings merge
Advanced drafts with current values before saving. These interactions use
the existing board IDs, loading path, and configuration format.

Backup rotation manages the 20 newest archives with generated KanbanPMS names.
The footer offers a manual backup and access to the archive folder. Imports
and template instances allocate a fresh board ID before saving. The quit path
offers retry or a return to the workspace when pending saves fail.
Card Undo restores moves and deletions by board and column ID. Drops while
filtered use visible card positions and preserve hidden card order.

Implemented viewport-based column fitting, compact column actions, board toolbar
menu, scrollable/resizable category sidebar, screen-safe initial window geometry,
card widths governed by columns, scrollable screen-bounded dialogs, aspect-preserving images, and window-owned
onboarding timers. Existing asynchronous
loading, save coordinator, category locks, and background backups remain in use.
Qt tests, captures and comparative benchmarks run serially with isolated
synthetic data. The density feature uses the existing UI thread and asynchronous
loading and saving paths.

The refined Detail + Compact Stack passed 164 automated tests. At default
fonts the first board begins within 90 logical px, and the ten-card Release
and nine-card Maintenance fixtures fit above the Ideas summary in the approved
Detailed + Compact view on the verified 1080p monitor.
The synthetic preview fit five and four full columns on physical 1080p at
100% and 125% effective app scaling respectively. Native 125% compositor
scaling and the full manual workflow remain open. Preserve the baseline `main` branch.
Classic GTK uses flat category rows, a shared menu and toolbar surface, and a
14 px board gutter at default app scale.
The workspace toolbar shows its current board while that board’s header is
offscreen and offers keyboard-accessible board navigation. The category selector
appears in the toolbar when the sidebar is hidden. Matching boards retain their
workflow columns during filtering. Done-type columns exclude their cards from
actionable deadline filters and display the stored date as reference.
Overflowing boards expose column navigation. Search summaries show filtered
counts even on collapsed boards, and active editors stay in view until Done.
Writable, loaded cards can be dragged from the viewer. Shift-drag selects
rendered text for copying.
Cards store Markdown text. Classic GTK and Bento open an editable formatted
document by default. The inline editor also offers highlighted Source and a
rendered preview of the source. Markup the formatted document cannot preserve
opens in Source mode. Rich mode converts common Markdown prefixes and
completed emphasis or inline code while typing.
The editor starts with room for four lines and grows with the document.
Both layouts use one toolbar and place card metadata in a collapsed
details section. Source and preview share the editor's insets and palette.
Markdown reading and editing share uniform, indented headings, soft section
tints, callout accents, fenced code styling, and table-header tints. The rich
editor and writable viewer derive tri-state heading checkboxes from the tasks
directly under each heading, up to the next Markdown heading. Viewer changes
use workspace Undo and the existing autosave
path. Rich text uses the document's undo history.
At default scale Markdown headings use 16 px semibold, body text uses 15 px,
and checklist text uses 14 px monospace. The editor has a 16 px document inset
and shares section spacing with the viewer.
The viewer shows heading and unordered list markers alongside formatted content.
Standalone checklist lines are supported without rewriting stored shorthand. Compact summaries use 13 px titles and 12 px metadata.
Compact cards share the same summary padding and fixed action slot across
appearance presets. The row stays steady during hover and board loading.
Bento shares the GTK typography and padding across the workspace and cards,
with its own rounded surfaces.
Bento separates cards with soft lower shadows and uses surface tints for
boards and columns. Focus and drop targets have visible outlines.

See [tasks](TODO.md), [build instructions](BUILD.md), the
[1080p baseline review](docs/ui-review/REPORT.md), and the
[Detail + Compact Stack review](docs/ui-review/detail-compact/REPORT.md).

Recovery snapshots and personal artifacts are outside the project under
`../.KanbanPMS-recovery/2026-11-29/`. Disposable environments and generated packages
are excluded from Git. Real user data is never used by the preview script.
