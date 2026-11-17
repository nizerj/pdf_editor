"""Where the app runs from: a source checkout or a PyInstaller-built binary.

In a binary (`sys.frozen`), everything the app needs is bundled: data files
live under `sys._MEIPASS`, there is no .venv to switch to and no dependency
to check, and "restart myself" means running the executable again.
"""
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
SOURCE_DIR = Path(__file__).resolve().parent.parent  # project folder when running from source


def bundle_dir():
    """Folder with the bundled files (binary) or the project folder (source)."""
    return Path(getattr(sys, "_MEIPASS", SOURCE_DIR)) if FROZEN else SOURCE_DIR


def relaunch_command(script, argv):
    """Command that starts the app again with `argv`."""
    if FROZEN:
        return [sys.executable, *argv]
    return [sys.executable, str(script), *argv]
