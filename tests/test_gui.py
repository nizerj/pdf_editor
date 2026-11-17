"""GUI layer: JS bridge (Api), file dialogs and HTML assembly. No window is opened."""
import re

import pymupdf
import pypdf
import pytest

import main
from pdf_toolbox.gui import dialogs, html
from pdf_toolbox.gui.api import Api

# Everything pywebview will expose to JavaScript. Adding a feature? Add its
# public Api methods here; anything else must be private (leading underscore).
EXPOSED = {
    "window", "doc", "pdf_path",
    "open_pdf", "render_page",
    "auto_detect_page",
    "save_fillable",
    "pick_merge_files", "merge_pdfs",
    "edit_open_pdf", "edit_render_page", "edit_rotate", "edit_crop", "edit_reset_crop", "edit_save",
    "pick_compress_file", "compress_pdf",
    "add_image", "image_estimate",
}


def test_main_reexports_api():
    assert main.Api is Api


def test_api_public_surface():
    assert {n for n in dir(Api()) if not n.startswith("_")} == EXPOSED


# ---- dialogs ---------------------------------------------------------------

def test_ask_open_pdf(fake_window):
    assert dialogs.ask_open_pdf(fake_window(None)) is None
    assert dialogs.ask_open_pdf(fake_window(["/a.pdf", "/b.pdf"])) == "/a.pdf"
    win = fake_window("/c.pdf")
    assert dialogs.ask_open_pdf(win) == "/c.pdf"
    assert win.calls[0][1] == {"allow_multiple": False, "file_types": dialogs.PDF_FILE_TYPES}


def test_ask_open_pdfs(fake_window):
    assert dialogs.ask_open_pdfs(fake_window([])) is None
    assert dialogs.ask_open_pdfs(fake_window(("/a.pdf", "/b.pdf"))) == ["/a.pdf", "/b.pdf"]
    assert dialogs.ask_open_pdfs(fake_window("/a.pdf")) == ["/a.pdf"]


def test_ask_save_pdf(fake_window):
    assert dialogs.ask_save_pdf(fake_window(None), "x.pdf") is None
    assert dialogs.ask_save_pdf(fake_window(["/o/out"]), "x.pdf") == "/o/out.pdf"
    win = fake_window("/o/OUT.PDF")
    assert dialogs.ask_save_pdf(win, "x.pdf") == "/o/OUT.PDF"
    assert win.calls[0][1]["save_filename"] == "x.pdf"


# ---- Api glue ----------------------------------------------------------------

def test_open_pdf_and_render(fake_window, sample_pdf):
    api = Api()
    api.window = fake_window(None, [sample_pdf])
    assert api.open_pdf() == {"ok": False}
    assert api.open_pdf() == {"ok": True, "path": sample_pdf, "page_count": 2, "field_names": []}
    assert api.render_page(1, 0.5)["ok"] is True


def test_save_fillable(fake_window, sample_pdf, tmp_path):
    api = Api()
    assert api.save_fillable({}) == {"ok": False, "error": "No PDF loaded"}
    api.window = fake_window(None, str(tmp_path / "out"), str(tmp_path / "bad.pdf"))
    api.doc, api.pdf_path = pymupdf.open(sample_pdf), sample_pdf
    assert api.save_fillable({}) == {"ok": False}  # canceled
    assert api.window.calls[0][1]["save_filename"] == "test_sample_fillable.pdf"
    assert api.save_fillable({}) == {"ok": True, "path": str(tmp_path / "out.pdf")}
    res = api.save_fillable({"0": [{"name": "a", "x": "abc", "y": 0, "w": 1, "h": 1}]})
    assert res["ok"] is False and "abc" in res["error"]


def test_merge_via_api(fake_window, sample_pdf, merge_pdf, tmp_path):
    api = Api()
    assert api.merge_pdfs([sample_pdf]) == {"ok": False, "error": "Need at least 2 files"}
    api.window = fake_window(None, str(tmp_path / "m.pdf"))
    assert api.merge_pdfs([sample_pdf, merge_pdf]) == {"ok": False}  # canceled
    assert api.merge_pdfs([sample_pdf, merge_pdf]) == {"ok": True, "path": str(tmp_path / "m.pdf")}
    api.window = fake_window([sample_pdf, merge_pdf])
    assert api.pick_merge_files() == {"ok": True, "files": [sample_pdf, merge_pdf]}


# ---- HTML assembly -------------------------------------------------------------

@pytest.fixture(scope="module")
def page():
    return html.build_html()


def test_no_placeholders_left(page):
    assert "{{" not in page


@pytest.mark.parametrize("view", html.VIEWS, ids=lambda v: v.id)
def test_every_view_is_wired(page, view):
    for name in ("view.html", "view.css", *view.scripts):
        assert (html.WEB_DIR / "views" / view.id / name).is_file(), name
    assert f"onclick=\"switchTab('{view.id}', this)\">{view.label}</button>" in page
    assert f'<div id="view-{view.id}" class="view' in page


def test_only_first_view_active(page):
    assert page.count('class="view active"') == 1
    assert page.count('class="nav-btn active"') == 1
    assert f'<div id="view-{html.VIEWS[0].id}" class="view active">' in page


def test_ui_handlers_exist(page):
    """Every function called from markup (onclick/oninput/onchange) is defined in the JS.

    Plain names must be global functions; `Namespace.name` needs `const Namespace = ...`
    whose returned object exports `name`.
    """
    script = page.split("<script>")[1]
    defined = set(re.findall(r"(?:async\s+)?function\s+(\w+)\s*\(", script))
    called = set(re.findall(r'on(?:click|input|change)="([\w.]+)\(', page))
    assert called
    for call in called:
        if "." not in call:
            assert call in defined, call
            continue
        namespace, name = call.split(".")
        body = re.search(rf"const {namespace} = \(\(\) => \{{(.*?)\n\}}\)\(\);", script, re.S)
        assert body, f"namespace {namespace} not defined"
        exported = re.findall(r"\n  return \{([^}]*)\};", body.group(1))
        assert exported and name in re.findall(r"\w+", exported[-1]), call
        assert re.search(rf"function {name}\s*\(", body.group(1)), call


def test_api_calls_exist(page):
    """Every pywebview.api.<name>(...) used by the JS is a public Api method."""
    used = set(re.findall(r"pywebview\.api\.(\w+)\(", page))
    assert used and used <= {n for n in EXPOSED if callable(getattr(Api(), n, None))}


def test_compress_levels_match_backend(page):
    from pdf_toolbox.features import compress
    assert re.findall(r'name="cp-level" value="(\w+)"', page) == list(compress.LEVELS)


def test_element_ids_are_unique(page):
    ids = re.findall(r'\bid="([^"]+)"', page)
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})


# ---- Edit Pages (crop / rotate) through the bridge -------------------------------------

def test_edit_pages_flow(fake_window, sample_pdf, tmp_path):
    api = Api()
    assert api.edit_rotate(0, 90) == {"ok": False, "error": "No PDF loaded"}
    out = tmp_path / "edited"
    api.window = fake_window(sample_pdf, str(out))
    assert api.edit_open_pdf() == {"ok": True, "path": sample_pdf, "page_count": 2}

    page = api.edit_render_page(0, 1.0)
    assert (page["width"], page["height"], page["rotation"], page["cropped"]) == (612, 792, 0, False)
    assert "existing_fields" not in page
    fitted = api.edit_render_page(0, 1.0, [306, 1000])
    assert fitted["scale"] == 0.5 and fitted["width"] == 306

    assert api.edit_rotate(0, 90) == {"ok": True, "pages": 1}
    assert api.edit_render_page(0, 1.0)["rotation"] == 90
    assert api.edit_rotate(0, -90, True) == {"ok": True, "pages": 2}
    assert api.edit_rotate(0, 45)["ok"] is False

    assert api.edit_crop(1, [0, 0, 5, 5])["error"].startswith("Selection too small")
    assert api.edit_crop(1, [10, 20, 310, 420]) == {"ok": True, "pages": 1}
    cropped = api.edit_render_page(1, 1.0)
    # the page now shows exactly the 300 x 400 pt selection, as displayed
    assert cropped["cropped"] and (cropped["page_width"], cropped["page_height"]) == (300, 400)
    assert api.edit_reset_crop(1) == {"ok": True, "pages": 1}
    assert api.edit_render_page(1, 1.0)["cropped"] is False
    api.edit_crop(1, [10, 20, 310, 420])

    assert api.edit_save() == {"ok": True, "path": str(out) + ".pdf"}
    assert api.window.calls[-1][1]["save_filename"] == "test_sample_edited.pdf"
    saved = pymupdf.open(str(out) + ".pdf")
    assert [p.rotation for p in saved] == [0, 270]
    assert (saved[1].rect.width, saved[1].rect.height) == (300, 400)
    assert api.edit_render_page(5)["ok"] is False


def test_edit_open_cancel_and_bad_file(fake_window, tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    api = Api()
    api.window = fake_window(None, str(bad))
    assert api.edit_open_pdf() == {"ok": False}
    res = api.edit_open_pdf()
    assert res["ok"] is False and res["error"]
    assert api.edit_save() == {"ok": False, "error": "No PDF loaded"}


def test_render_page_fit_keeps_old_calls_unchanged(sample_pdf):
    api = Api()
    api.doc = pymupdf.open(sample_pdf)
    assert api.render_page(0, 1.0) == api.render_page(0, 1.0, None)
    fitted = api.render_page(0, 1.5, [612, 396])
    assert fitted["scale"] == 0.5 and fitted["height"] == 396


# ---- Compress through the bridge --------------------------------------------------

def test_compress_flow(fake_window, photo_pdf, tmp_path):
    import os
    api = Api()
    api.window = fake_window(None, photo_pdf, None, str(tmp_path / "small"))
    assert api.pick_compress_file() == {"ok": False}
    assert api.pick_compress_file() == {"ok": True, "path": photo_pdf, "size": os.path.getsize(photo_pdf)}
    assert api.compress_pdf(photo_pdf, "extreme")["error"] == "Unknown compression level: extreme"
    assert api.compress_pdf("", "light")["error"] == "Choose a PDF file first"
    assert api.compress_pdf(photo_pdf, "high") == {"ok": False}  # save dialog canceled
    res = api.compress_pdf(photo_pdf, "high")
    assert res["ok"] and res["path"] == str(tmp_path / "small.pdf")
    assert res["new_size"] < res["original_size"] == os.path.getsize(photo_pdf)
    assert api.window.calls[-1][1]["save_filename"] == "photo_compressed.pdf"



# ---- Images & figures in the Fillable Editor -----------------------------------------

def test_open_pdf_reports_existing_field_names(fake_window, sample_pdf, tmp_path):
    form = tmp_path / "form.pdf"
    api = Api()
    api._build_fillable_pdf(sample_pdf, str(form), {"0": [
        {"name": "b", "type": "text", "x": 10, "y": 10, "w": 50, "h": 20},
        {"name": "a", "type": "checkbox", "x": 10, "y": 40, "w": 12, "h": 12}]})
    api.window = fake_window(str(form))
    assert api.open_pdf()["field_names"] == ["a", "b"]


def _svg(tmp_path):
    path = tmp_path / "fig.svg"
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50">'
                    '<rect width="100" height="50" fill="#00ff00"/></svg>')
    return str(path)


def test_add_image_and_estimate(fake_window, tmp_path):
    api = Api()
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"nope")
    api.window = fake_window(None, str(bad), "testing/image.png", _svg(tmp_path))
    assert api.add_image() == {"ok": False}
    assert "not a supported image" in api.add_image()["error"]
    img = api.add_image()
    assert img["ok"] and img["kind"] == "raster" and (img["width"], img["height"]) == (1280, 1280)
    assert img["preview"].startswith("data:image/") and img["image_id"].startswith("img_")
    assert api.window.calls[-1][1]["file_types"][0].startswith("Images and figures")
    est = api.image_estimate(img["image_id"], 200, 200)
    assert est["ok"] and est["compressed"]["bytes"] < est["original"]["bytes"]
    fig = api.add_image()
    assert fig["kind"] == "vector" and api.image_estimate(fig["image_id"], 100, 50)["vector"] is True
    assert api.image_estimate("img_missing", 1, 1) == {"ok": False, "error": "Image no longer available"}


def test_export_with_images_and_linked_fields_on_rotated_cropped_page(fake_window, sample_pdf, tmp_path):
    src = tmp_path / "src.pdf"
    doc = pymupdf.open(sample_pdf)
    doc[0].set_cropbox(pymupdf.Rect(50, 50, 562, 742))
    doc[0].set_rotation(90)
    doc.save(src)
    api = Api()
    api.window = fake_window(str(src), _svg(tmp_path), str(tmp_path / "out.pdf"))
    api.open_pdf()
    fig = api.add_image()
    res = api.save_fillable({"0": [
        {"type": "image", "image_id": fig["image_id"], "name": "fig", "x": 40, "y": 60, "w": 100, "h": 50},
        {"name": "who", "type": "text", "x": 40, "y": 200, "w": 150, "h": 20, "default": "me"},
        {"name": "who", "type": "text", "x": 40, "y": 240, "w": 150, "h": 20, "default": "me"}]})
    assert res == {"ok": True, "path": str(tmp_path / "out.pdf")}
    out = pymupdf.open(res["path"])
    page = out[0]
    pix = page.get_pixmap()
    assert pix.pixel(90, 85)[:3] == (0, 255, 0)           # figure drawn where it was placed
    shown = [tuple(round(v) for v in (w.rect * page.rotation_matrix).normalize()) for w in page.widgets()]
    assert shown == [(40, 200, 190, 220), (40, 240, 190, 260)]   # fields where they were drawn
    assert list(pypdf.PdfReader(res["path"]).get_fields()) == ["who"]  # linked: one field
