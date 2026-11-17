import os

import pymupdf
import pypdf
import pytest

from pdf_toolbox.features import fillable


def _widgets(path, page=0):
    return {w.field_name: w for w in pymupdf.open(str(path))[page].widgets()}


def test_default_output_name():
    assert fillable.default_output_name("/a/b/form.v2.pdf") == "form.v2_fillable.pdf"


def test_style_params():
    assert fillable.get_style_params("invisible") == (None, None, 0, False)
    fill, border, width, force = fillable.get_style_params("plain")
    assert fill is None and border is not None and (width, force) == (1, True)
    assert fillable.get_style_params("unknown") == fillable.get_style_params("blue")


def test_same_name_and_type_links_boxes_other_conflicts_get_unique_names(sample_pdf, tmp_path):
    out = tmp_path / "out.pdf"
    box = {"type": "text", "x": 10, "y": 10, "w": 50, "h": 15}
    fillable.build_fillable_pdf(sample_pdf, out, {"0": [
        dict(box, name="a"), dict(box, name="a", y=40), dict(box, name=" a ", y=70),   # linked (multi-fill)
        dict(box, name="a", type="checkbox", y=100),                                   # same name, other type
        dict(box, name="", y=130),                                                     # unnamed
    ]})
    widgets = [w.field_name for w in pymupdf.open(str(out))[0].widgets()]
    assert widgets == ["a", "a", "a", "a_2", "field_0_2"]
    assert set(pypdf.PdfReader(out).get_fields()) == {"a", "a_2", "field_0_2"}


def test_checkbox_checked_values(sample_pdf, tmp_path):
    out = tmp_path / "out.pdf"
    values = ["true", "YES", "1", "x", "On", "checked", "false", "", "no"]
    fillable.build_fillable_pdf(sample_pdf, out, {0: [
        {"name": f"c{i}", "type": "checkbox", "x": 10 + 20 * i, "y": 10, "w": 14, "h": 14, "default": v}
        for i, v in enumerate(values)
    ]})
    widgets = _widgets(out)
    checked = [v for i, v in enumerate(values) if widgets[f"c{i}"].field_value not in ("Off", False, "")]
    assert checked == ["true", "YES", "1", "x", "On", "checked"]


def test_fields_on_second_page_and_acroform(sample_pdf, tmp_path):
    out = tmp_path / "out.pdf"
    fillable.build_fillable_pdf(sample_pdf, out, {"1": [
        {"name": "p2", "type": "multiline", "x": 10, "y": 10, "w": 100, "h": 50},
    ]})
    assert "p2" in _widgets(out, page=1)
    assert set(pypdf.PdfReader(out).get_fields()) == {"p2"}


def test_bad_field_raises_and_does_not_create_target(sample_pdf, tmp_path):
    out = tmp_path / "out.pdf"
    with pytest.raises(ValueError):
        fillable.build_fillable_pdf(sample_pdf, out, {"0": [{"name": "x", "x": "abc", "y": 0, "w": 1, "h": 1}]})
    assert not os.path.exists(out)


# ---- multi-filling: same name -> one field, several widgets ------------------------------

def _linked_form(sample_pdf, tmp_path, fields):
    out = tmp_path / "linked.pdf"
    fillable.build_fillable_pdf(sample_pdf, out, fields)
    return out


def test_linked_text_boxes_share_one_value(sample_pdf, tmp_path):
    out = _linked_form(sample_pdf, tmp_path, {
        "0": [{"name": "client", "type": "text", "x": 50, "y": 50, "w": 150, "h": 20, "default": "ACME"}],
        "1": [{"name": "client", "type": "text", "x": 80, "y": 90, "w": 120, "h": 20, "default": "ACME"}],
    })
    fields = pypdf.PdfReader(out).get_fields()
    assert list(fields) == ["client"] and len(fields["client"]["/Kids"]) == 2 and fields["client"]["/V"] == "ACME"
    # linked across pages -> viewers must redraw copies on pages that were not open while typing
    assert bool(pypdf.PdfReader(out).trailer["/Root"]["/AcroForm"]["/NeedAppearances"]) is True

    doc = pymupdf.open(str(out))
    page = doc[0]                         # keep the page alive while editing its widget
    first = next(page.widgets())
    first.field_value = "Globex"          # fill ONE of them, like a user in a PDF viewer
    first.update()
    doc = pymupdf.open("pdf", doc.tobytes())
    assert [w.field_value for p in doc for w in p.widgets()] == ["Globex", "Globex"]


def test_linked_checkboxes(sample_pdf, tmp_path):
    out = _linked_form(sample_pdf, tmp_path, {"0": [
        {"name": "agree", "type": "checkbox", "x": 50, "y": 50, "w": 14, "h": 14, "default": "true"},
        {"name": "agree", "type": "checkbox", "x": 50, "y": 300, "w": 14, "h": 14, "default": "true"},
    ]})
    fields = pypdf.PdfReader(out).get_fields()
    assert list(fields) == ["agree"] and fields["agree"]["/V"] == "/Yes"
    assert "/NeedAppearances" not in pypdf.PdfReader(out).trailer["/Root"]["/AcroForm"]  # same page only
    kids = [k.get_object() for k in fields["agree"]["/Kids"]]
    assert [k["/AS"] for k in kids] == ["/Yes", "/Yes"] and all("/T" not in k for k in kids)


def test_linked_multiline_keeps_field_flags_on_parent(sample_pdf, tmp_path):
    out = _linked_form(sample_pdf, tmp_path, {"0": [
        {"name": "notes", "type": "multiline", "x": 50, "y": 50, "w": 200, "h": 60},
        {"name": "notes", "type": "multiline", "x": 50, "y": 200, "w": 200, "h": 60},
    ]})
    field = pypdf.PdfReader(out).get_fields()["notes"]
    assert int(field["/Ff"]) & 4096 and field["/FT"] == "/Tx"
    assert all(w.field_flags & 4096 for w in pymupdf.open(str(out))[0].widgets())


def test_acroform_lists_top_level_fields_once(sample_pdf, tmp_path):
    out = _linked_form(sample_pdf, tmp_path, {"0": [
        {"name": "x", "type": "text", "x": 50, "y": 50, "w": 100, "h": 20},
        {"name": "x", "type": "text", "x": 50, "y": 90, "w": 100, "h": 20},
        {"name": "y", "type": "text", "x": 50, "y": 130, "w": 100, "h": 20},
    ]})
    acro_fields = [f.get_object()["/T"] for f in pypdf.PdfReader(out).trailer["/Root"]["/AcroForm"]["/Fields"]]
    assert acro_fields == ["x", "y"]


# ---- placement on rotated / cropped pages ---------------------------------------------

@pytest.mark.parametrize("offset", [False, True], ids=["mediabox-at-origin", "offset-mediabox"])
@pytest.mark.parametrize("crop", [False, True], ids=["full", "cropped"])
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_fields_appear_where_drawn(tmp_path, rotation, crop, offset):
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    if offset:
        doc.xref_set_key(page.xref, "MediaBox", "[50 -30 662 762]")
    doc = pymupdf.open("pdf", doc.tobytes())
    if crop:
        doc[0].set_cropbox(pymupdf.Rect(100, 120, 500, 640))
    doc[0].set_rotation(rotation)
    src = tmp_path / "src.pdf"
    doc.save(src)

    drawn = (40, 60, 160, 100)  # as drawn in the editor (displayed coordinates)
    out = tmp_path / "out.pdf"
    fillable.build_fillable_pdf(str(src), out, {"0": [
        {"name": "f", "type": "text", "x": drawn[0], "y": drawn[1], "w": 120, "h": 40, "default": "x"}]})
    page = pymupdf.open(str(out))[0]
    widget = next(page.widgets())
    shown = widget.rect * page.rotation_matrix
    shown.normalize()
    assert tuple(round(v, 3) for v in shown) == drawn
    annot = pypdf.PdfReader(out).pages[0]["/Annots"][0].get_object()
    assert int(annot["/MK"].get("/R", 0)) == rotation
