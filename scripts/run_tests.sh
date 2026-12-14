#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.." || exit 1

python -m compileall -q .
python -W error::ResourceWarning -m unittest discover -s tests -q
if python -c 'import pytest' >/dev/null 2>&1; then
    python -m pytest -q
else
    echo "pytest is not installed; unittest suite passed. Install dev dependencies with: python -m pip install -r requirements-dev.txt"
fi
bash -n scripts/*.sh
echo "JARVIS validation completed successfully."
