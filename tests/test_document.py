import base64

from pdf_toolbox.features import document, fillable


def test_has_page(sample_doc):
    assert document.has_page(sample_doc, 0)
    assert document.has_page(sample_doc, len(sample_doc) - 1)
    assert not document.has_page(sample_doc, -1)
    assert not document.has_page(sample_doc, len(sample_doc))
    assert not document.has_page(None, 0)


def test_render_page_returns_png_and_size(sample_doc):
    res = document.render_page(sample_doc[0], 0, "2")
    assert res["scale"] == 2.0
    assert (res["width"], res["height"]) == (1224, 1584)
    assert base64.b64decode(res["image"]).startswith(b"\x89PNG")
    assert res["existing_fields"] == []


def test_existing_fields_round_trip(sample_pdf, tmp_path):
    out = tmp_path / "filled.pdf"
    fillable.build_fillable_pdf(sample_pdf, out, {"0": [
        {"name": "t", "type": "text", "x": 50, "y": 60, "w": 120, "h": 20, "default": "hi"},
        {"name": "m", "type": "multiline", "x": 50, "y": 100, "w": 200, "h": 60},
        {"name": "c", "type": "checkbox", "x": 50, "y": 180, "w": 16, "h": 16},
    ]})
    doc = document.open_document(str(out))
    fields = {f["name"]: f for f in document.extract_existing_fields(doc[0], 0)}
    assert {n: f["type"] for n, f in fields.items()} == {"t": "text", "m": "multiline", "c": "checkbox"}
    assert fields["t"]["default"] == "hi"
    assert round(fields["t"]["x"]) == 50 and round(fields["t"]["y"]) == 60
    assert all(f["style"] == "blue" and f["id"].startswith("f_") for f in fields.values())


def test_fit_scale(sample_doc):
    page = sample_doc[0]  # 612 x 792 pt
    assert document.fit_scale(page, 612, 792) == 1.0
    assert document.fit_scale(page, 1224, 792) == 1.0            # height limits
    assert document.fit_scale(page, 306, 5000) == 0.5            # width limits
    assert document.fit_scale(page, 1, 1) == document.MIN_FIT_SCALE
    assert document.fit_scale(page, 10**6, 10**6) == document.MAX_FIT_SCALE


def test_fit_scale_uses_rotated_size(sample_doc):
    page = sample_doc[0]
    page.set_rotation(90)  # now shown as 792 x 612
    assert document.fit_scale(page, 792, 612) == 1.0


def test_in_memory_doc_can_overwrite_its_source(sample_pdf, tmp_path):
    import shutil
    path = tmp_path / "copy.pdf"
    shutil.copy(sample_pdf, path)
    doc = document.open_document_in_memory(path)
    doc[0].set_rotation(90)
    document.save_copy(doc, path)  # overwrite the file the document came from
    assert document.open_document(str(path))[0].rotation == 90
    assert doc[1].get_text() == document.open_document(sample_pdf)[1].get_text()  # doc still usable


def test_edited_output_name():
    assert document.edited_output_name("/a/b/scan.pdf") == "scan_edited.pdf"
