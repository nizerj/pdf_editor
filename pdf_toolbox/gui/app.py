"""Create the desktop window and start the GUI event loop."""
import webview

from .. import detach, linux_libs
from ..dependencies import pywebview_gui
from .api import Api
from .html import build_html

WINDOW_TITLE = "PDF Toolbox"
WINDOW_SIZE = (1220, 820)
BACKGROUND_COLOR = "#121316"


def _report_ready(window):
    """Runs in a background thread once the GUI loop starts (see detach.py)."""
    if window.events.loaded.wait(detach.START_TIMEOUT):
        detach.notify_ready()


def run():
    # load libraries fetched into .venv/vendor-libs (e.g. libxcb-cursor) before Qt starts
    linux_libs.preload()
    api = Api()
    win = webview.create_window(
        WINDOW_TITLE,
        html=build_html(),
        js_api=api,
        width=WINDOW_SIZE[0],
        height=WINDOW_SIZE[1],
        background_color=BACKGROUND_COLOR,
    )
    api.window = win
    webview.start(_report_ready, (win,), gui=pywebview_gui())
