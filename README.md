# PDF Toolbox & Editor

A desktop PDF utility built with Python (`pywebview`, `PyMuPDF`, `pypdf`, and `reportlab`).

## Features
- **Interactive Form Builder / Fillable PDF Editor**:
  - Draw custom text inputs, multiline areas, and checkboxes directly onto PDF pages.
  - Auto-detection of form fields based on PDF vector rectangles and underline cues.
  - Multiple visual field styling presets (Blue-ish, Discrete Gray, Plain outline, Invisible).
  - **Images & figures**: the *Image* tool places PNG/JPEG/WebP/GIF/BMP/TIFF images or SVG
    figures (SVG stays vector). Each image is embedded *Compressed* (150 dpi at its placed size,
    JPEG quality 75 for photos - transparency kept - or a lossless palette PNG for logos and
    diagrams; never larger than the original) or in *Original quality*. The panel shows both sizes.
  - **Multi-filling**: boxes with the same name and type are linked - in the exported PDF they
    are one field, so filling any of them fills all (also across pages). Link by renaming a box,
    with *Fill together with*, or by pasting a linked copy (Ctrl+Shift+V). A "×N" tab marks
    linked boxes. New boxes always get unique names, so nothing links by accident.
  - **Keyboard shortcuts**: Del delete · Ctrl+C / Ctrl+X copy / cut · Ctrl+V paste a copy (same
    size, type, style and value; new name) · Ctrl+Shift+V paste a linked copy · Ctrl+D duplicate ·
    Ctrl+Z / Ctrl+Y undo / redo · arrows move 1 pt (Shift: 10 pt) · Esc deselect · PgUp / PgDn pages.
  - Fields and images stay where they were drawn on rotated and cropped pages.
  - Export fillable AcroForm PDF documents.
- **Edit Pages** (crop & rotate):
  - Crop: drag on a page to select the area to keep, then *Apply Crop* (this page or all pages).
    Cropping is non-destructive: *Reset Crop* brings the full page back.
  - Rotate pages 90° clockwise or counter-clockwise (this page or all pages).
  - Saves the result as a new PDF.
- **Compress PDF** with three levels:
  - *Light*: lossless (removes unused data, recompresses). Looks exactly the same.
  - *Medium*: images downsampled to 150 dpi (JPEG quality 75), fonts subset.
  - *High*: images downsampled to 96 dpi (JPEG quality 50), fonts subset. Smallest.
  - Text and vector graphics are never rasterized; if a file cannot get smaller, it is kept unchanged.
- **PDF Merger**:
  - Reorder and merge multiple PDF documents into a single document.
- **Multi-Page & Large Document Support**:
  - Zoom controls, **Fit** (whole page fits the window; follows page changes and
    window resizing), pagination, and varying page dimensions (including double spreads).
- **Runs detached from the terminal**: closing the terminal does not close the app.

## Requirements & Installation
Tested with Python 3.12. Dependencies (see `requirements.txt`): PyMuPDF >= 1.26.1,
pypdf >= 3.17, reportlab >= 4.0, Pillow >= 10.1, pywebview >= 6.0 (+ Qt backend on Linux), plus the
development/build tools pytest and PyInstaller (not needed to run the app).
The minimum versions are the oldest ones the app was verified with.

Create the project virtualenv `.venv` and install everything into it:
```bash
./setup.sh
```
This is needed because many systems (e.g. Debian/Ubuntu) block `pip install`
into the system Python ("externally-managed-environment").

<details><summary>Manual setup / Windows</summary>

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt          # Linux / macOS
.venv\Scripts\python -m pip install -r requirements.txt      # Windows
```
</details>

**Linux note (Qt / libxcb-cursor0):** Qt 6.5+ needs the system library
`libxcb-cursor0` to open a window on X11. On Ubuntu it is in the *universe*
repository, so `apt install` often reports "Unable to locate package", and it
needs root anyway. `./setup.sh` works around this without root: it downloads
the distribution's own package (verified like apt: signed release file,
then index hash, then package hash), unpacks the library into
`.venv/vendor-libs/`, and the app loads it at start-up. To run only that step:
`python3 -m pdf_toolbox.linux_libs`. With root you can instead do:
`sudo add-apt-repository universe && sudo apt update && sudo apt install libxcb-cursor0`.
Automatic download supports Debian/Ubuntu and derivatives; on other distros
install `xcb-util-cursor` with your package manager.

Check what is installed at any time:
```bash
python3 -m pdf_toolbox.dependencies
```

## Running the Application
Three ways, pick any:

| How | Command | Notes |
|---|---|---|
| **Binary** | `./dist/PDF-Toolbox/PDF-Toolbox` | no Python needed; build it once with `./build.sh` (see below) |
| **All-in-one script** | `./run_start.sh` | setup → tests → start; stops at the first step that fails |
| **From source** | `python3 main.py` | after `./setup.sh` |

All of them start the app **detached from the terminal**: the command returns
as soon as the window is up and prints
`PDF Toolbox is running (pid …); you can close this terminal`. If the app fails
to start, the error is printed in the terminal instead. The app's output goes
to `~/.cache/pdf_toolbox/app.log` (`%LOCALAPPDATA%\pdf_toolbox\app.log` on Windows).
Options (for the binary, `run_start.sh` and `main.py` alike):
- `--foreground` keeps the app attached to the terminal (useful for debugging);
- `--self-test` checks every feature without opening a window, then exits.

Start-up order in `main.py` when running from source:
1. If the project virtualenv `.venv` (made by `./setup.sh`) exists, the app
   always runs inside it, whichever `python3` you started it with.
2. Otherwise it uses the current Python after checking its dependencies, and
   lists everything that is missing if something is.
3. The GUI starts detached (see above).

A binary carries everything inside it and skips steps 1-2.

`main.py` also sets `QTWEBENGINE_DISABLE_SANDBOX=1` (unless already set),
because QtWebEngine refuses to run as root with its sandbox enabled (the app
only displays its own local page).

## Building the Binary
```bash
./build.sh             # -> dist/PDF-Toolbox/PDF-Toolbox  (folder + executable, starts in ~2 s)
./build.sh --onefile   # -> dist/PDF-Toolbox              (one single file, ~250 MB; unpacks
                       #    itself on every start, so it takes ~15 s to open)
```
`build.sh` uses PyInstaller from `.venv` (running `./setup.sh` first if needed),
bundles the UI files, the Qt web engine and - on Linux - `libxcb-cursor`, then
runs the new binary's `--self-test`; it stops at the first error. The recipe is
`pdf_toolbox.spec`. The folder build is what you copy to another machine: move
the whole `dist/PDF-Toolbox/` folder (the executable needs its `_internal/`
folder next to it). A binary runs on the same OS family it was built on
(build on Linux for Linux, on Windows for Windows; only the Linux build has
been tested). `dist/` and `build/` are not tracked by git.

## Running Verification Tests
```bash
./run_tests.sh            # uses .venv if present
# or directly (settings in pytest.ini):
.venv/bin/python -m pytest -v
```

## Project Structure
```
main.py                      entry point (python3 main.py)
setup.sh                     creates .venv and installs requirements.txt
run_tests.sh                 runs the test suite (inside .venv if present)
run_start.sh                 setup -> tests -> start, stopping at the first failure
build.sh                     builds the binary with PyInstaller (dist/PDF-Toolbox)
pdf_toolbox.spec             PyInstaller recipe used by build.sh
pdf_toolbox/
  dependencies.py            start-up check for required libraries (stdlib only)
  linux_libs.py              fetches/preloads native libs Qt needs on Linux (libxcb-cursor), no root
  detach.py                  runs the GUI detached from the terminal (+ start-up handshake, log)
  runtime.py                 running from source or as a PyInstaller binary (paths, relaunch)
  selftest.py                --self-test: every feature once, without a window
  features/                  one module per feature - pure PDF logic, no GUI code
    document.py              open/render pages, fit-to-page scale, page coordinates, read form fields, save copies
    auto_detect.py           guess form fields from drawings / underscores
    fillable.py              build the fillable (AcroForm) PDF, incl. linked (multi-fill) fields
    images.py                images & SVG figures: load, compress/encode, place on pages
    crop.py                  crop pages to an on-screen selection (non-destructive CropBox)
    rotate.py                rotate pages by 90 degrees
    compress.py              light / medium / high compression
    merge.py                 concatenate PDFs
    fields.py                shared field/item dict model (form boxes and image items)
  gui/                       everything pywebview / front-end related
    app.py                   creates the window and starts the GUI
    api.py                   Api: the JS bridge (window.pywebview.api), delegates to features/
    dialogs.py               native open/save file dialogs
    html.py                  assembles the page from web/ and holds the VIEWS registry
    web/
      index.html             page shell
      app.css, app.js        shared styles (incl. page viewer) and helpers (setStatus, switchTab, viewerFitBox)
      views/<id>/            one folder per sidebar tab: view.html, view.css, view.js
        fillable/            Fillable Editor tab: view.js + one script per feature
                             (history.js, multifill.js, images.js, shortcuts.js)
        pages/               Edit Pages tab (crop & rotate)
        compress/            Compress PDF tab
        merge/               Merge PDFs tab
tests/                       one test module per feature + test_gui.py
  conftest.py                shared fixtures (sample PDFs in testing/, photo-like PDF, fake dialog window)
testing/                     sample PDFs used by the tests
```

## Adding a New Feature
Keep the same split - PDF logic in `features/`, GUI glue in `gui/`:

1. **Logic**: create `pdf_toolbox/features/<feature>.py` with plain functions
   (paths / PyMuPDF objects in, plain data out). No `webview` imports here.
2. **Bridge**: add a public method to `Api` in `pdf_toolbox/gui/api.py` that
   shows any dialogs (`gui/dialogs.py`), calls your feature and returns a dict
   with at least `{"ok": bool}`. pywebview exposes *every public attribute* of
   `Api` to JavaScript, so helpers and extra state must start with `_`.
3. **Front-end**:
   - new sidebar tab: add `pdf_toolbox/gui/web/views/<id>/` with `view.html`,
     `view.css` and `view.js`, then register it in `VIEWS` in `gui/html.py`;
   - extending an existing tab: edit that view's files; a sizeable new feature
     of a tab gets its own script in the view folder, listed in that view's
     `scripts` in `VIEWS` (see the Fillable Editor).
   All views live in one page and share one JS scope. New views wrap their JS
   in a namespace object (`const MyView = (() => { ...; return { open, save }; })();`,
   called as `onclick="MyView.open()"`, see `views/pages/view.js`) and prefix
   their element ids (e.g. `ep-`, `cp-`). Tests check handlers and unique ids.
4. **Tests**: add `tests/test_<feature>.py`, and add the new `Api` method
   names to `EXPOSED` in `tests/test_gui.py`.
5. **New library?** Add it to `requirements.txt` *and* to `REQUIRED` (needed
   to run the app) or `TOOLS` (dev/build only) in `pdf_toolbox/dependencies.py`
   (a test checks that they match).
6. **Binary**: add a quick check of the feature to `pdf_toolbox/selftest.py`
   (build.sh runs it on every new binary). Files read at run time must be
   listed in `datas` in `pdf_toolbox.spec`; modules imported dynamically in
   `hiddenimports`.
