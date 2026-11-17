"""Crop must keep exactly what was selected on screen, whatever the page rotation."""
import pymupdf
import pytest

from pdf_toolbox.features import crop


def _doc(offset_mediabox=False):
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    for i in range(0, 612, 40):  # asymmetric content: any mix-up changes the pixels
        y = (i * 7) % 700
        page.draw_rect(pymupdf.Rect(i, y, i + 30, y + 60), color=(i / 612, 0.2, 1 - i / 612), fill=(i / 612, 0.5, 0.3))
    page.insert_text((50, 100), "TOP LEFT", fontsize=30)
    page.insert_text((400, 750), "BOTTOM RIGHT", fontsize=20)
    if offset_mediabox:
        doc.xref_set_key(page.xref, "MediaBox", "[50 -30 662 762]")
    return pymupdf.open("pdf", doc.tobytes())


def _crop_keeps_selection(doc, rect):
    expected = doc[0].get_pixmap(clip=pymupdf.Rect(rect))  # what the user selected on screen
    assert crop.crop_page(doc[0], rect)
    for page in (doc[0], pymupdf.open("pdf", doc.tobytes())[0]):  # in memory and after saving
        pix = page.get_pixmap()
        assert (pix.width, pix.height) == (expected.width, expected.height)
        assert pix.samples == expected.samples


@pytest.mark.parametrize("offset", [False, True], ids=["mediabox-at-origin", "offset-mediabox"])
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_crop_is_pixel_exact(rotation, offset):
    doc = _doc(offset)
    doc[0].set_rotation(rotation)
    _crop_keeps_selection(doc, (100, 150, 400, 500))        # first crop
    _crop_keeps_selection(doc, (20, 30, 200, 250))          # crop an already cropped page
    doc[0].set_rotation((rotation + 90) % 360)
    _crop_keeps_selection(doc, (10, 10, 120, 90))           # rotate after cropping, crop again


def test_selection_is_clamped_to_page():
    doc = _doc()
    assert crop.crop_page(doc[0], (-50, -50, 100, 120))
    assert doc[0].rect == pymupdf.Rect(0, 0, 100, 120)


def test_too_small_selection_is_rejected():
    doc = _doc()
    assert not crop.crop_page(doc[0], (10, 10, 15, 300))
    assert not crop.crop_page(doc[0], (700, 10, 800, 300))  # entirely off the page
    assert not crop.is_cropped(doc[0])


def test_reset_crop_restores_full_page():
    doc = _doc()
    full = doc[0].get_pixmap().samples
    crop.crop_page(doc[0], (100, 100, 300, 300))
    assert crop.is_cropped(doc[0])
    crop.reset_crop(doc[0])
    assert not crop.is_cropped(doc[0])
    assert doc[0].get_pixmap().samples == full


def test_crop_pages_counts_pages(double_spread_pdf):
    doc = pymupdf.open(double_spread_pdf)
    assert crop.crop_pages(doc, range(len(doc)), (0, 0, 612, 792)) == len(doc)
    assert doc[0].rect == pymupdf.Rect(0, 0, 612, 792)  # left half of the spread
