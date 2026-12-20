#!/usr/bin/env bash
# Create the project virtualenv (.venv) and install everything from requirements.txt.
# Usage: ./setup.sh            (uses python3)
#        PYTHON=python3.12 ./setup.sh
set -e
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"

if ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
  echo "Creating virtual environment in .venv using $PYTHON ..."
  rm -rf .venv
  if ! "$PYTHON" -m venv .venv; then
    rm -rf .venv
    echo
    echo "Could not create a virtualenv. On Debian/Ubuntu install the venv module first:"
    echo "    sudo apt install python3-venv"
    exit 1
  fi
fi

echo "Installing package and dev/build extras into .venv ..."
.venv/bin/python -m pip install -e ".[dev,build]"

echo
echo "Checking native libraries needed by Qt (Linux) ..."
.venv/bin/python -m pdf_toolbox.linux_libs || true

echo
.venv/bin/python -m pdf_toolbox.dependencies || true
echo
echo "Setup complete. Start the app with:  python3 main.py"
echo "Run the tests with:                  ./run_tests.sh"
