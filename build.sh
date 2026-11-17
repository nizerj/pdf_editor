#!/usr/bin/env bash
# Build the standalone PDF Toolbox executable with PyInstaller (uses .venv).
#
#   ./build.sh             dist/PDF-Toolbox/PDF-Toolbox   folder + executable, starts in ~2 s (default)
#   ./build.sh --onefile   dist/PDF-Toolbox               a single file; unpacks itself at every
#                                                         start, so it starts much slower (~15 s)
#
# The new binary is checked with its own --self-test; the script stops at the first error.
set -euo pipefail
cd "$(dirname "$0")"

ONEFILE=0
case "${1:-}" in
  "") ;;
  --onefile) ONEFILE=1 ;;
  *) echo "usage: $0 [--onefile]" >&2; exit 2 ;;
esac

if ! .venv/bin/python -c "import PyInstaller" >/dev/null 2>&1; then
  echo "==> .venv or PyInstaller missing: running ./setup.sh first"
  ./setup.sh
fi

if [ "$(uname -s)" = "Linux" ]; then
  # libxcb-cursor (Qt on X11) goes into the binary so it runs where the system lacks it
  .venv/bin/python -m pdf_toolbox.linux_libs \
    || echo "warning: libxcb-cursor could not be fetched; the binary will need it installed on the system" >&2
fi

echo "==> Building with PyInstaller (takes a few minutes)"
rm -rf build dist/PDF-Toolbox
PDF_TOOLBOX_ONEFILE=$ONEFILE .venv/bin/python -m PyInstaller --noconfirm --clean --log-level WARN pdf_toolbox.spec

if [ "$ONEFILE" = 1 ]; then BINARY=dist/PDF-Toolbox; else BINARY=dist/PDF-Toolbox/PDF-Toolbox; fi

echo "==> Checking the new binary"
"$BINARY" --self-test
rm -rf build  # PyInstaller's intermediate files (only useful when debugging a build)

echo
echo "Built: $BINARY  ($(du -sh dist/PDF-Toolbox | cut -f1) in dist/PDF-Toolbox)"
echo "Start it with:  ./$BINARY"
