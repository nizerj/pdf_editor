# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for the PDF Toolbox binary. Build it with ./build.sh
# (or: .venv/bin/python -m PyInstaller --noconfirm pdf_toolbox.spec).
#
#   default          dist/PDF-Toolbox/PDF-Toolbox   folder with the executable: starts fast
#   PDF_TOOLBOX_ONEFILE=1   dist/PDF-Toolbox        one single file: easier to copy around,
#                                                   but unpacks itself (~600 MB) at every start
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH)
APP_NAME = "PDF-Toolbox"
IS_LINUX = sys.platform.startswith("linux")
ONEFILE = os.environ.get("PDF_TOOLBOX_ONEFILE") == "1"

# files read at run time: the UI page (HTML/CSS/JS) and pywebview's own scripts
datas = [(str(ROOT / "pdf_toolbox" / "gui" / "web"), "pdf_toolbox/gui/web")]
datas += collect_data_files("webview", subdir="js")

# Linux: libxcb-cursor (needed by Qt on X11) fetched by setup.sh into .venv/vendor-libs,
# bundled so the binary also runs where the system does not have it
binaries = []
vendor = ROOT / ".venv" / "vendor-libs"
if IS_LINUX and (vendor / "libxcb-cursor.so.0").exists():
    binaries.append((str(vendor / "libxcb-cursor.so.0"), "."))

# pywebview imports its GUI backend at run time, invisible to PyInstaller's analysis
if IS_LINUX:
    hiddenimports = ["webview.platforms.qt", "qtpy.QtWebEngineWidgets", "qtpy.QtWebEngineCore",
                     "qtpy.QtWebChannel", "qtpy.QtNetwork"]
elif sys.platform == "darwin":
    hiddenimports = ["webview.platforms.cocoa"]
else:
    hiddenimports = ["webview.platforms.winforms", "webview.platforms.edgechromium"]

excludes = [
    "tkinter",                                   # not used
    # optional AI layout / markdown add-ons of newer PyMuPDF (imported inside try/except):
    # unused here, and they drag in onnxruntime + numpy and model files
    "pymupdf.layout", "pymupdf_layout", "pymupdf4llm", "onnxruntime", "numpy", "yaml",
    "webview.platforms.gtk", "webview.platforms.cef", "webview.platforms.android", "gi",
    "PyQt5", "PySide2", "PySide6",               # the app uses PyQt6 through qtpy
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

if ONEFILE:  # one self-contained executable: dist/PDF-Toolbox
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=APP_NAME,
              console=True, upx=False, strip=False)  # console: start-up messages stay visible
else:        # dist/PDF-Toolbox/PDF-Toolbox + dist/PDF-Toolbox/_internal/
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APP_NAME,
              console=True, upx=False, strip=False)
    coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME, upx=False, strip=False)
