#!/usr/bin/env bash
# One command to get PDF Toolbox running from source:
#   1. setup   (.venv + dependencies, ./setup.sh)
#   2. tests   (./run_tests.sh)
#   3. start   (main.py; extra arguments are passed on, e.g. --foreground)
# Stops at the first step that fails: later steps are not run.
set -uo pipefail
cd "$(dirname "$0")"

run_step() {
  local number=$1 name=$2
  shift 2
  echo
  echo "=== Step $number/3: $name ==="
  "$@"
  local status=$?
  if [ $status -ne 0 ]; then
    echo
    echo "*** Step $number/3 ($name) failed (exit code $status). Stopping here." >&2
    exit $status
  fi
}

run_step 1 "Setup" ./setup.sh
run_step 2 "Tests" ./run_tests.sh -q
run_step 3 "Start PDF Toolbox" .venv/bin/python main.py "$@"
