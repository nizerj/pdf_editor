"""Check that the third-party libraries the app needs are installed.

Standard library only, so it works before anything is installed:

    python3 -m pdf_toolbox.dependencies     # print a report, exit 1 if something is missing

main.py runs `ensure_or_exit()` before importing the GUI: if the project
virtualenv (.venv, created by setup.sh) exists the app always runs with its
Python; only without .venv is the current interpreter checked and used.
"""
import importlib.util
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from . import linux_libs

PROJECT_DIR = Path(__file__).resolve().parent.parent
VENV_DIR = PROJECT_DIR / ".venv"


@dataclass(frozen=True)
class Requirement:
    dist: str         # name on PyPI / in requirements.txt
    module: str       # name used in `import ...`
    min_version: str


# Needed to run the app. Keep REQUIRED + TOOLS in sync with requirements.txt
# (tests/test_dependencies.py checks this).
REQUIRED = (
    Requirement("PyMuPDF", "pymupdf", "1.26.1"),
    Requirement("pypdf", "pypdf", "3.17.0"),
    Requirement("reportlab", "reportlab", "4.0.0"),
    Requirement("Pillow", "PIL", "10.1.0"),
    Requirement("pywebview", "webview", "6.0"),
)

# Development / build tools from requirements.txt. Not needed to run the app:
# they are only reported by `python -m pdf_toolbox.dependencies` (and setup.sh).
TOOLS = (
    Requirement("pytest", "pytest", "7.0.0"),
    Requirement("pyinstaller", "PyInstaller", "6.0.0"),
)

# Qt bindings pywebview can use on Linux: (binding package, web engine module).
QT_BINDINGS = (
    ("PyQt6", "PyQt6.QtWebEngineWidgets"),
    ("PySide6", "PySide6.QtWebEngineWidgets"),
    ("PyQt5", "PyQt5.QtWebEngineWidgets"),
    ("PySide2", "PySide2.QtWebEngineWidgets"),
)


def _has_module(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):  # parent package missing / broken
        return False


def _version_tuple(text):
    """"1.24.3" -> (1, 24, 3); stops at the first non-numeric part ("2.0rc1" -> (2, 0))."""
    parts = []
    for piece in text.split("."):
        match = re.match(r"\d+", piece)
        if not match:
            break
        parts.append(int(match.group()))
        if match.end() != len(piece):
            break
    return tuple(parts)


def _too_old(installed, minimum):
    a, b = _version_tuple(installed), _version_tuple(minimum)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) < b + (0,) * (width - len(b))


def _installed_version(dist):
    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return None


def _check_requirement(req):
    """Return a problem description, or None if `req` is satisfied."""
    spec = f"{req.dist}>={req.min_version}"
    if not _has_module(req.module):
        if req.module == "pymupdf" and _has_module("fitz"):
            return f"{spec}: installed PyMuPDF is too old (it only provides `fitz`, not `pymupdf`)"
        return f"{spec}: not installed (`import {req.module}` fails)"
    version = _installed_version(req.dist)
    if version and _too_old(version, req.min_version):
        return f"{spec}: version {version} is too old"
    return None


def _gtk_available():
    if not _has_module("gi"):
        return False
    try:
        import gi
        for webkit in ("4.1", "4.0"):
            try:
                gi.require_version("WebKit2", webkit)
                return True
            except ValueError:
                continue
    except Exception:
        pass
    return False


def _missing_lib_warning(soname):
    text = f"system library {soname} not found; Qt cannot open a window on X11 without it. "
    if soname in linux_libs.FETCHABLE:
        return text + ("Fix without root: run ./setup.sh (or python3 -m pdf_toolbox.linux_libs), "
                       f"or: sudo apt install {linux_libs.FETCHABLE[soname]}")
    return text + "Install it with your system package manager."


def _check_gui_backend(platform):
    """pywebview brings its own backend on Windows/macOS; Linux needs Qt or GTK."""
    problems, warnings = [], []
    if not platform.startswith("linux"):
        return problems, warnings
    qt = _qt_binding()
    gtk = _gtk_available()
    if qt is None and not gtk:
        problems.append('GUI backend for pywebview (Linux): not installed - pip install "pywebview[qt]"')
    if qt and not gtk:  # pywebview prefers GTK when present; Qt libs only matter otherwise
        qpa = os.environ.get("QT_QPA_PLATFORM", "")
        uses_x11 = qpa.startswith("xcb") or (not qpa and not os.environ.get("WAYLAND_DISPLAY"))
        if uses_x11:
            warnings += [_missing_lib_warning(lib) for lib in linux_libs.missing_for_qt()]
    return problems, warnings


def _qt_binding():
    """Name of the first usable Qt binding (with web engine), or None."""
    if not _has_module("qtpy"):
        return None
    return next((binding for binding, engine in QT_BINDINGS if _has_module(engine)), None)


def pywebview_gui(platform=sys.platform):
    """Backend to pass to webview.start(gui=...).

    On Linux pywebview tries GTK first and prints a traceback when it is absent
    before falling back to Qt; ask for Qt directly in that case. Otherwise
    return None (pywebview's default choice).
    """
    if platform.startswith("linux") and not _gtk_available() and _qt_binding():
        return "qt"
    return None


def check(platform=sys.platform, include_tools=False):
    """Return (problems, warnings): lists of human-readable strings.

    Missing TOOLS are only reported (as warnings) when include_tools is true.
    """
    problems = [p for p in (_check_requirement(r) for r in REQUIRED) if p]
    gui_problems, warnings = _check_gui_backend(platform)
    if include_tools:
        warnings += [f"(dev tool) {p}" for p in (_check_requirement(t) for t in TOOLS) if p]
    return problems + gui_problems, warnings


def report(problems, warnings):
    lines = []
    if problems:
        lines.append(f"PDF Toolbox: missing dependencies for {sys.executable}:")
        lines += [f"  - {p}" for p in problems]
        lines.append("Fix: run ./setup.sh (creates .venv and installs requirements.txt),")
        lines.append("     or, inside a virtualenv of your choice: pip install -r requirements.txt")
    lines += [f"Warning: {w}" for w in warnings]
    return "\n".join(lines)


def venv_python(venv_dir=VENV_DIR):
    """Path of the project virtualenv's interpreter, or None if there is none."""
    exe = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return exe if exe.exists() else None


def _running_in(venv_dir):
    try:
        return Path(sys.prefix).resolve() == venv_dir.resolve()
    except OSError:
        return False


def ensure_or_exit(script, argv=()):
    """Run inside the project .venv if there is one; otherwise check the current Python.

    1. .venv exists and we are not in it -> restart `script` with .venv's Python.
    2. Check dependencies of the interpreter we are running in: print warnings,
       or print what is missing and exit(1).
    """
    venv_exe = venv_python()
    if venv_exe and not _running_in(VENV_DIR):
        cmd = [str(venv_exe), str(script), *argv]
        if os.name == "nt":
            sys.exit(subprocess.call(cmd))
        os.execv(cmd[0], cmd)

    problems, warnings = check()
    if problems:
        print(report(problems, warnings), file=sys.stderr)
        sys.exit(1)
    if warnings:
        print(report([], warnings), file=sys.stderr)


if __name__ == "__main__":
    found_problems, found_warnings = check(include_tools=True)
    print(report(found_problems, found_warnings) or "All dependencies are installed.")
    sys.exit(1 if found_problems else 0)
