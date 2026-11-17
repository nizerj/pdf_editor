#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# Prefer the project virtualenv created by ./setup.sh.
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY="${PYTHON:-python3}"; fi

if ! "$PY" -c "import pytest" >/dev/null 2>&1; then
  echo "pytest is not installed for $PY."
  echo "Run ./setup.sh first (creates .venv and installs requirements.txt)."
  exit 1
fi

echo "Running PDF Editor test suite with $PY ..."
"$PY" -m pytest -v "$@"
echo "All tests passed successfully!"
