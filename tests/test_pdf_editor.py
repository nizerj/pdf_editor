import os
import tempfile
import pytest
import pymupdf
import pypdf
import main

# Fixtures (sample_pdf, merge_pdf, ...) come from tests/conftest.py


def test_api_render_page(sample_pdf):
    api = main.Api()
    api.doc = pymupdf.open(sample_pdf)
    api.pdf_path = sample_pdf

    # Valid page 0
    res0 = api.render_page(0, scale=1.0)
    assert res0["ok"] is True
    assert "image" in res0
    assert res0["width"] == 612
    assert res0["height"] == 792

    # Scaled page
    res_scaled = api.render_page(0, scale=2.0)
    assert res_scaled["ok"] is True
    assert res_scaled["width"] == 1224
    assert res_scaled["height"] == 1584

    # Out of bounds
    assert api.render_page(-1)["ok"] is False
    assert api.render_page(999)["ok"] is False


def test_api_auto_detect_page(sample_pdf):
    api = main.Api()
    api.doc = pymupdf.open(sample_pdf)
    api.pdf_path = sample_pdf

    # Valid page 0
    res = api.auto_detect_page(0, style="blue")
    assert res["ok"] is True
    fields = res["fields"]
    assert len(fields) > 0

    field_types = {f["type"] for f in fields}
    assert "checkbox" in field_types or "text" in field_types or "multiline" in field_types

    # Out of bounds
    assert api.auto_detect_page(-1)["ok"] is False
    assert api.auto_detect_page(999)["ok"] is False


def test_build_fillable_pdf(sample_pdf):
    api = main.Api()
    api.doc = pymupdf.open(sample_pdf)
    api.pdf_path = sample_pdf

    fields_p0 = [
        {"name": "test_text", "type": "text", "style": "blue", "x": 50, "y": 50, "w": 120, "h": 20, "default": "Hello"},
        {"name": "test_multiline", "type": "multiline", "style": "discrete", "x": 50, "y": 100, "w": 200, "h": 60, "default": "Line 1\nLine 2"},
        {"name": "test_check", "type": "checkbox", "style": "plain", "x": 50, "y": 180, "w": 16, "h": 16, "default": "true"},
        {"name": "test_invis", "type": "text", "style": "invisible", "x": 50, "y": 210, "w": 100, "h": 20, "default": ""},
    ]

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        out_path = tmp.name

    try:
        api._build_fillable_pdf(sample_pdf, out_path, {"0": fields_p0})
        assert os.path.exists(out_path)
        assert os.path.getsize(out_path) > 0

        # Validate with pypdf
        reader = pypdf.PdfReader(out_path)
        assert len(reader.pages) == 2
        form_fields = reader.get_fields()
        assert form_fields is not None
        assert "test_text" in form_fields
        assert "test_multiline" in form_fields
        assert "test_check" in form_fields

        # Validate with PyMuPDF
        doc = pymupdf.open(out_path)
        widgets = list(doc[0].widgets())
        widget_names = [w.field_name for w in widgets]
        assert "test_text" in widget_names
        assert "test_multiline" in widget_names
        assert "test_check" in widget_names
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


def test_build_fillable_empty_fields(sample_pdf):
    api = main.Api()
    api.doc = pymupdf.open(sample_pdf)
    api.pdf_path = sample_pdf

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        out_path = tmp.name

    try:
        api._build_fillable_pdf(sample_pdf, out_path, {})
        assert os.path.exists(out_path)
        reader = pypdf.PdfReader(out_path)
        assert len(reader.pages) == 2
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


def test_merge_pdfs(sample_pdf, merge_pdf):
    api = main.Api()
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        out_path = tmp.name

    try:
        writer = pypdf.PdfWriter()
        for f in [sample_pdf, merge_pdf]:
            writer.append(f)
        with open(out_path, "wb") as fp:
            writer.write(fp)

        reader = pypdf.PdfReader(out_path)
        # sample has 2 pages, merge has 1 page -> 3 pages total
        assert len(reader.pages) == 3
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


def test_double_spread_handling(double_spread_pdf):
    api = main.Api()
    api.doc = pymupdf.open(double_spread_pdf)
    api.pdf_path = double_spread_pdf

    res = api.render_page(0, scale=1.0)
    assert res["ok"] is True
    assert res["width"] == 1224
    assert res["height"] == 792

    auto = api.auto_detect_page(0)
    assert auto["ok"] is True
    assert len(auto["fields"]) > 0


def test_large_size_multi_page(large_size_pdf):
    api = main.Api()
    api.doc = pymupdf.open(large_size_pdf)
    api.pdf_path = large_size_pdf
    assert len(api.doc) == 5

    for p in range(5):
        r = api.render_page(p, scale=0.5)
        assert r["ok"] is True
        a = api.auto_detect_page(p)
        assert a["ok"] is True
