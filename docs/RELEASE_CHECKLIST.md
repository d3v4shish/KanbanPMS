# Release Checklist

Use this checklist before publishing a public source release.

## Public Tree

- Confirm the public branch is an orphan branch with no private history.
- Confirm `_kanban_data/`, `_kanban_backups/`, `.kanbanpms_logs/`, build output,
  dist output, virtual environments, caches, benchmark outputs, and local temp
  folders are not tracked.
- Confirm packaged binaries are not committed.
- Confirm `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, `.gitattributes`, and
  `.gitignore` are present.

## Validation

```bash
python -m compileall main.py common ui tests
QT_QPA_PLATFORM=offscreen python -m pytest
git diff --check
```

Audit tracked files:

```bash
git ls-files | grep -E '(^_kanban_data/|^_kanban_backups/|^\.kanbanpms_logs/|^dist/|^build/|^tmp/|__pycache__|\.pyc$|\.pytest_cache|\.venv|\.uv-cache|\.kanban\.lock|\.stale|\.log$)'
```

The audit command should print nothing.

## Source Bundle Smoke Test

This is optional for a source-only release, but useful before tags:

```bash
QT_QPA_PLATFORM=offscreen python scripts/build_pyqt_bundle.py
git status --short --ignored
```

Generated files under `dist/` and `build/` must remain ignored and untracked.
