# KanbanPMS

Local-first PyQt5 desktop Kanban app for personal project tracking. Baseline:
`ffdaf8780c7a6e62725a095ac5213cd6e27e3dcb`; redesign branch: `ui/1080p-revamp`.

## Selected contract

Keep stacked collapsible boards and full Markdown content inline. Use dense,
flat native desktop controls. At 1920×1080 physical resolution support 100% and
125% desktop scaling, including panels and decorations. Default-size viewports
must fit five columns at 100% and four at 125%; additional columns scroll within
their board. Vertical scrolling belongs to the board stack. No task schema,
storage, or CLI changes; the uncommitted attention-system prototype is excluded.

## Implementation and verification

Implemented viewport-based column fitting, compact column actions, board toolbar
menu, scrollable/resizable category sidebar, screen-safe initial window geometry,
card widths governed by columns, scrollable screen-bounded dialogs, aspect-preserving images, and window-owned
onboarding timers. Existing asynchronous
loading, save coordinator, category locks, and background backups remain in use.
Qt tests run serially with one session-owned QApplication. No worker agents used.

See [tasks](TODO.md), [build instructions](BUILD.md), and
[review evidence](docs/ui-review/REPORT.md). Implementation does not establish
physical-screen or interaction acceptance. Preserve the baseline `main` branch.

Recovery snapshots and personal artifacts are outside the project under
`../.KanbanPMS-recovery/2026-11-29/`. Disposable environments and generated packages
are excluded from Git. Real user data is never used by the preview script.
