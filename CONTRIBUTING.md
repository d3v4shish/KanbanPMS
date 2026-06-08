# Contributing

Keep changes small, direct, and easy to review.

## Development Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Windows, use `.\.venv\Scripts\python.exe` instead of activating with
`source`.

## Validation

Run these before opening a pull request:

```bash
python -m compileall main.py common ui tests
QT_QPA_PLATFORM=offscreen python -m pytest
git diff --check
```

## Repository Hygiene

- Do not commit runtime workspaces, lock files, logs, caches, virtual
  environments, build output, or packaged binaries.
- Keep PyQt as the production app path unless the change explicitly targets the
  experimental Rust prototype.
- Prefer simple functions and explicit code over speculative abstraction.
- Add focused tests when behavior changes.
