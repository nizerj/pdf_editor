"""Assemble the single-page HTML UI from the files in gui/web/.

    web/index.html          page shell with {{STYLES}} {{NAV}} {{VIEWS}} {{SCRIPTS}}
    web/app.css, app.js     shared shell styles / helpers (setStatus, switchTab)
    web/views/<id>/         one folder per sidebar tab:
        view.html           inner markup of <div id="view-<id>" class="view">
        view.css            styles for that view
        view.js             behaviour for that view (+ optional extra scripts, one per
                            feature of the view, listed in View.scripts)

All CSS is inlined into one <style> and all JS into one <script>, so the
result is a self-contained page passed to pywebview as `html=`. JS files share
one global scope, in this order: app.js, then each view in VIEWS order.
"""
from dataclasses import dataclass
from html import escape
from pathlib import Path

WEB_DIR = Path(__file__).parent / "web"


@dataclass(frozen=True)
class View:
    id: str      # folder name under web/views/ and DOM id suffix ("view-<id>")
    label: str   # sidebar button text
    scripts: tuple = ("view.js",)  # JS files of the view, in load order


# Sidebar tabs, in display order. The first one is shown at start-up.
VIEWS = (
    View("fillable", "Fillable Editor",
         scripts=("view.js", "history.js", "multifill.js", "images.js", "shortcuts.js")),
    View("pages", "Edit Pages"),
    View("compress", "Compress PDF"),
    View("merge", "Merge PDFs"),
)


def _read(*parts):
    return (WEB_DIR.joinpath(*parts)).read_text(encoding="utf-8")


def _indent(text, prefix):
    return "".join(prefix + line if line.strip() else line for line in text.splitlines(keepends=True))


def _nav_button(view, active):
    cls = "nav-btn active" if active else "nav-btn"
    return (
        f'  <button class="{cls}" onclick="switchTab(\'{view.id}\', this)">'
        f"{escape(view.label)}</button>"
    )


def _view_block(view, active):
    cls = "view active" if active else "view"
    inner = _indent(_read("views", view.id, "view.html"), "    ")
    return f'  <div id="view-{view.id}" class="{cls}">\n{inner}  </div>\n'


def build_html(views=VIEWS):
    styles = [_read("app.css")] + [_read("views", v.id, "view.css") for v in views]
    scripts = [_read("app.js")] + [_read("views", v.id, name) for v in views for name in v.scripts]
    nav = [_nav_button(v, i == 0) for i, v in enumerate(views)]
    blocks = [_view_block(v, i == 0) for i, v in enumerate(views)]

    page = _read("index.html")
    for key, value in (
        ("STYLES", _indent("\n".join(styles), "  ")),
        ("NAV", "\n".join(nav)),
        ("VIEWS", "\n".join(blocks).rstrip("\n")),
        ("SCRIPTS", "\n".join(scripts)),
    ):
        placeholder = "{{" + key + "}}"
        if placeholder not in page:
            raise ValueError(f"index.html is missing the {placeholder} placeholder")
        page = page.replace(placeholder, value)
    return page
