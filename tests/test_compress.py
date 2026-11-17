import os

import pymupdf
import pytest

from pdf_toolbox.features import compress, fillable


def _size(data):
    return len(data)


def test_levels_reduce_photo_pdf_progressively(photo_pdf):
    original = open(photo_pdf, "rb").read()
    sizes = {name: _size(compress.compress_bytes(original, name)) for name in compress.LEVELS}
    assert sizes["light"] < len(original)
    assert sizes["medium"] < sizes["light"]
    assert sizes["high"] < sizes["medium"]


@pytest.mark.parametrize("level", list(compress.LEVELS))
def test_content_survives(photo_pdf, level):
    out = pymupdf.open("pdf", compress.compress_bytes(open(photo_pdf, "rb").read(), level))
    src = pymupdf.open(photo_pdf)
    assert len(out) == len(src)
    for a, b in zip(src, out):
        assert a.get_text() == b.get_text()          # text is still text
        assert len(b.get_images()) == len(a.get_images())
        assert a.rect == b.rect


def test_light_is_visually_lossless(photo_pdf):
    out = pymupdf.open("pdf", compress.compress_bytes(open(photo_pdf, "rb").read(), "light"))
    src = pymupdf.open(photo_pdf)
    assert out[0].get_pixmap().samples == src[0].get_pixmap().samples


@pytest.mark.parametrize("level", list(compress.LEVELS))
def test_form_fields_survive(sample_pdf, tmp_path, level):
    form = tmp_path / "form.pdf"
    fillable.build_fillable_pdf(sample_pdf, form, {"0": [
        {"name": "name", "type": "text", "x": 50, "y": 50, "w": 150, "h": 20, "default": "Ann"},
        {"name": "ok", "type": "checkbox", "x": 50, "y": 90, "w": 14, "h": 14, "default": "true"},
    ]})
    out = tmp_path / "small.pdf"
    compress.compress_pdf(form, out, level)
    widgets = {w.field_name: w.field_value for w in pymupdf.open(out)[0].widgets()}
    assert widgets["name"] == "Ann"
    assert widgets["ok"] not in (False, "Off", "")


def test_already_small_file_is_kept(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    data = doc.tobytes(**compress.SAVE_OPTIONS)
    src = tmp_path / "tiny.pdf"
    src.write_bytes(data)
    out = tmp_path / "out.pdf"
    result = compress.compress_pdf(src, out, "high")
    assert result.new_size <= result.original_size
    if result.kept_original:
        assert out.read_bytes() == data


def test_compress_in_place_and_result(photo_pdf, tmp_path):
    path = tmp_path / "same.pdf"
    path.write_bytes(open(photo_pdf, "rb").read())
    result = compress.compress_pdf(path, path, "medium")
    assert result.original_size > result.new_size == os.path.getsize(path)
    assert not result.kept_original


def test_unknown_level_fails_before_writing(photo_pdf, tmp_path):
    out = tmp_path / "out.pdf"
    with pytest.raises(ValueError):
        compress.compress_pdf(photo_pdf, out, "extreme")
    assert not out.exists()


def test_default_output_name():
    assert compress.default_output_name("/x/report.final.pdf") == "report.final_compressed.pdf"
