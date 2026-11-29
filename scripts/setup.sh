#!/bin/sh
# Run from any directory; install only project-local tooling and dependencies.
set -eu
KANBAN_PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$KANBAN_PROJECT_ROOT"
mkdir -p .tools
export UV_CACHE_DIR="$KANBAN_PROJECT_ROOT/.tools/uv-cache"
if [ ! -x .tools/uv ]; then
    curl --fail --location https://astral.sh/uv/0.11.32/install.sh -o .tools/uv-install.sh
    UV_INSTALL_DIR="$KANBAN_PROJECT_ROOT/.tools" UV_NO_MODIFY_PATH=1 sh .tools/uv-install.sh
fi
export UV_PYTHON_INSTALL_DIR="$KANBAN_PROJECT_ROOT/.tools/python"
.tools/uv venv --clear --python 3.11.14 .venv
.tools/uv pip sync --python .venv/bin/python requirements-lock.txt
