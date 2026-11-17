import re

from pdf_toolbox.features import auto_detect


def test_detects_fields_with_expected_shape(sample_doc):
    fields = auto_detect.detect_fields(sample_doc[0], 0, style="plain")
    assert fields
    for i, f in enumerate(fields, start=1):
        assert set(f) == {"id", "name", "type", "style", "x", "y", "w", "h", "default"}
        assert f["style"] == "plain" and f["default"] == ""
        assert f["type"] in ("text", "multiline", "checkbox")
        # names are <kind>_<page number>_<running index>
        assert re.fullmatch(rf"(check|text|area|line)_1_{i}", f["name"])


def test_default_style_is_blue(sample_doc):
    assert {f["style"] for f in auto_detect.detect_fields(sample_doc[0], 0)} == {"blue"}


def test_no_heavily_overlapping_duplicates(large_size_pdf):
    import pymupdf
    doc = pymupdf.open(large_size_pdf)
    for p in range(len(doc)):
        seen = []
        for f in auto_detect.detect_fields(doc[p], p):
            box = (f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"])
            assert not auto_detect._is_duplicate(box, seen)
            seen.append(box)


def test_is_duplicate():
    seen = [(0, 0, 10, 10)]
    assert auto_detect._is_duplicate((1, 1, 10, 10), seen)      # mostly inside
    assert not auto_detect._is_duplicate((8, 8, 18, 18), seen)  # small corner overlap
    assert not auto_detect._is_duplicate((20, 20, 30, 30), seen)
