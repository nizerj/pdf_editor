"""PDF Toolbox entry point: `python3 main.py`.

The code lives in the pdf_toolbox package:
    pdf_toolbox/features/   one module per feature (document, auto_detect, fillable, merge)
    pdf_toolbox/gui/        window, JS bridge (Api), dialogs, HTML/CSS/JS front-end

Start-up order (running from source; a binary built by build.sh has
everything bundled and skips steps 1-2):
  1. If the project virtualenv (.venv, created by ./setup.sh) exists, the app
     always runs inside it (restarting with .venv's Python if needed).
  2. Otherwise the current Python is used, after checking that every
     dependency is installed (a list of what is missing is printed if not).
  3. The GUI is started detached from the terminal, so closing the terminal
     does not close the app (`--foreground` keeps it attached; see detach.py).
"""
import os
import sys

from pdf_toolbox import dependencies, detach, runtime


SELF_TEST_FLAG = "--self-test"  # check everything works, without opening a window


def __getattr__(name):
    # `main.Api` stays importable (used by tests) without importing the GUI at start-up.
    if name == "Api":
        from pdf_toolbox.gui.api import Api
        return Api
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def main():
    # QtWebEngine (Chromium) refuses to start as root while its sandbox is enabled.
    # The app only shows its own local page, so the sandbox is turned off; an
    # explicit value in the environment still wins. Set before the restart into
    # .venv so the restarted process inherits it.
    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    argv = sys.argv[1:]
    if not runtime.FROZEN:  # a binary carries its own dependencies
        dependencies.ensure_or_exit(__file__, argv)
    if SELF_TEST_FLAG in argv:
        from pdf_toolbox import selftest
        sys.exit(selftest.run())
    if detach.should_detach(argv):
        sys.exit(detach.launch_detached(__file__, argv))
    from pdf_toolbox.gui.app import run
    run()


if __name__ == "__main__":
    main()
