"""`main.py --self-test` / `PDF-Toolbox --self-test`: check the app works, without a display.

Runs every feature once on a generated PDF (fillable export with a linked field
and an image, crop, rotate, compress, merge), builds the UI page and checks the
GUI backend is importable. Used by build.sh to verify a freshly built binary.
Prints one line per check; exit code 0 only if everything passed.
"""
import importlib
import os
import sys
import tempfile
import traceback

from . import runtime


def _sample_pdf(path):
    import pymupdf
    doc = pymupdf.open()
    for i in range(2):
        page = doc.new_page(width=612, height=792)
        page.insert_text((72, 72), f"Self-test page {i + 1}", fontsize=16)
        page.draw_rect(pymupdf.Rect(72, 100, 300, 130), color=(0, 0, 0))
    doc.save(path)


def _checks(tmp):
    import pymupdf
    import pypdf
    from PIL import Image

    from .features import compress, crop, fillable, images, merge, rotate
    from .gui.html import VIEWS, build_html

    src = os.path.join(tmp, "src.pdf")
    _sample_pdf(src)

    def ui_page():
        page = build_html()
        assert all(f'id="view-{v.id}"' in page for v in VIEWS) and "{{" not in page

    def pywebview_files():
        import webview
        assert os.path.isfile(os.path.join(os.path.dirname(webview.__file__), "js", "api.js"))

    def gui_backend():
        if sys.platform.startswith("linux"):
            importlib.import_module("qtpy.QtWebEngineWidgets")  # Qt web engine is bundled
            from . import linux_libs
            missing = linux_libs.missing_for_qt()
            assert not missing, f"missing system libraries for Qt: {missing}"

    def fillable_with_image_and_linked_fields():
        png = os.path.join(tmp, "img.png")
        Image.new("RGB", (300, 150), (200, 30, 30)).save(png)
        asset = images.load_image(png)
        data = images.stamp_images(open(src, "rb").read(), {"0": [
            {"type": "image", "image_id": "a", "x": 72, "y": 300, "w": 200, "h": 100}]}, {"a": asset})
        out = os.path.join(tmp, "form.pdf")
        fillable.build_fillable_pdf(data, out, {"0": [
            {"name": "who", "type": "text", "x": 72, "y": 100, "w": 228, "h": 30, "default": "x"},
            {"name": "who", "type": "text", "x": 72, "y": 200, "w": 228, "h": 30, "default": "x"}]})
        fields = pypdf.PdfReader(out).get_fields()
        assert list(fields) == ["who"] and len(fields["who"]["/Kids"]) == 2
        assert len(pymupdf.open(out)[0].get_images()) == 1

    def crop_and_rotate():
        doc = pymupdf.open(src)
        assert crop.crop_page(doc[0], (50, 50, 350, 250))
        rotate.rotate_pages(doc, [0, 1], 90)
        doc = pymupdf.open("pdf", doc.tobytes())
        assert doc[0].rotation == 90 and (doc[0].rect.width, doc[0].rect.height) == (200, 300)

    def compress_levels():
        for level in compress.LEVELS:
            result = compress.compress_pdf(src, os.path.join(tmp, f"c_{level}.pdf"), level)
            assert result.new_size <= result.original_size

    def merge_pdfs():
        out = os.path.join(tmp, "merged.pdf")
        merge.merge_pdfs([src, src], out)
        assert len(pypdf.PdfReader(out).pages) == 4

    return [ui_page, pywebview_files, gui_backend, fillable_with_image_and_linked_fields,
            crop_and_rotate, compress_levels, merge_pdfs]


def run(out=sys.stdout):
    where = f"binary ({sys.executable})" if runtime.FROZEN else f"source ({runtime.SOURCE_DIR})"
    print(f"PDF Toolbox self-test - running from {where}", file=out)
    failed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for check in _checks(tmp):
            try:
                check()
                print(f"  ok      {check.__name__}", file=out)
            except Exception:
                failed += 1
                print(f"  FAILED  {check.__name__}", file=out)
                traceback.print_exc(file=out)
    print("Self-test passed." if not failed else f"Self-test: {failed} check(s) failed.", file=out)
    return 1 if failed else 0
