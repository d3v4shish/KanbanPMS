# Build and run

Supported verification environment: Ubuntu 26.04, CPython 3.11.14, PyQt5.
Host prerequisites: Python 3, curl, tar; dpkg-deb for Debian packaging.
Use the project root as working directory. Setup provisions pinned uv and Python
into isolated local storage, without activation or another project's environment.

```bash
./scripts/setup.sh
.venv/bin/python main.py
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
.venv/bin/python scripts/preview_ui.py
.venv/bin/python scripts/preview_ui.py --capture --scale 1.0
.venv/bin/python scripts/preview_ui.py --capture --scale 1.25
.venv/bin/python scripts/preview_ui.py --capture --client-width 1280 --client-height 720
.venv/bin/python scripts/build_linux_installer.py
```

Preview prints its disposable `/tmp/kanbanpms-layout-*` directory containing
synthetic JSON, settings, logs, and (with --capture) window.png and geometry.json.
It does not load personal boards. Close the window to stop an interactive preview.
Offscreen captures verify client rendering, not real desktop scaling or decorations.
Packages go under dist/linux; environments, caches and builds are disposable.
Application storage and backups remain configured through Settings.
