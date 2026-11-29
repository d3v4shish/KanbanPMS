# 1080p UI review — 2026-11-29

## Implemented and checked

Baseline main remains ffdaf8780c7a6e62725a095ac5213cd6e27e3dcb. UI work is on
ui/1080p-revamp; preview version 0.7.1~ui1080p1. The NVMe tree is untouched.
6,742 recovery files were verified by SHA-256; personal settings/data/backups are
preserved separately outside Git. See ../.KanbanPMS-recovery/2026-11-29 from the project root. No original or recovered personal workspace was activated.

Baseline tests: 132 passed with the initial Python 3.14 environment. Revised
suite: 138 passed on pinned Python 3.11.14 (the existing CI targets 3.11).
Tests include column fit/overflow, card inner widths, image aspect ratio and
restoration, long-dialog scrolling, and pending onboarding callback destruction.
An uncaptured Qt callback exception was reproduced: an onboarding retry lambda
accessed a deleted MainWindow. These callbacks now use window-owned timers.
The tests retain one QApplication and drain scheduled deletions between cases.
Earlier intermediate suites aborted; those runs are not passing evidence.

Clean project environment recreation via scripts/setup.sh succeeded with pinned
requirements. The executable and Debian package built locally. A bundled-executable
benchmark smoke test ran from /tmp, loaded the populated fixture, emitted readiness
JSON, and exited successfully. This does not qualify installation or upgrades.

## Rendered evidence

- [100% client rendering](100-percent.png): 1888×960 logical pixels; five columns fit.
- [125% client rendering](125-percent.png): 1510×768 logical pixels; four columns
  fit and the fifth is reachable through board horizontal scrolling.
- [1280×720 client rendering](1280x720.png): readable three-column viewport and
  accessible toolbar; remaining columns scroll horizontally.

All renders use synthetic boards with complete inline Markdown. Screenshots were
visually inspected. Geometry JSON beside each PNG records actual viewport/column
sizes. Images were fitted using Qt rich-text image formats, not CSS max-width
alone. Wide rich content retains a horizontal scrollbar inside its viewer.

Reproduce from the project root:

```bash
.venv/bin/python scripts/preview_ui.py --capture --scale 1.0
.venv/bin/python scripts/preview_ui.py --capture --scale 1.25
.venv/bin/python scripts/preview_ui.py --capture --client-width 1280 --client-height 720
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

## Limits and remaining acceptance

These are offscreen client renders at explicit dimensions. Their virtual screen
reports 800×600 (640×480 at scale 1.25); they do not prove compositor scaling,
window decoration/panel fit, multi-monitor behavior, accessibility, or physical
1080p usability. Manual end-to-end CRUD, drag-and-drop, keyboard, import/export,
archive/restore, and backup walkthroughs remain beyond automated test coverage.
VM installation/upgrade/removal is unrun: no usable VM tooling was discovered.
Do not call this a production-qualified release or install it automatically.

See ../../BENCHMARKS.md for serial baseline/revised startup measurements. Blog
capture is deferred: ~/Workspace/Blog/README.md and its inbox are absent. This
report preserves capture-ready reproduction steps and the demonstrated callback
lifetime finding; no alternative blog location was invented.

Fresh temporary launches log a missing-config message before generating defaults;
bundled readiness JSON confirms successful loading. No lock warnings occurred in
the final smoke run, which used a fresh isolated fixture.
