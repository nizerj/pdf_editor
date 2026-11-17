import pymupdf
import pytest

from pdf_toolbox.features import rotate


def test_rotate_both_ways(sample_doc):
    rotate.rotate_pages(sample_doc, [0], rotate.CLOCKWISE)
    assert sample_doc[0].rotation == 90
    assert (sample_doc[0].rect.width, sample_doc[0].rect.height) == (792, 612)
    rotate.rotate_pages(sample_doc, [0], rotate.COUNTER_CLOCKWISE)
    rotate.rotate_pages(sample_doc, [0], rotate.COUNTER_CLOCKWISE)
    assert sample_doc[0].rotation == 270
    assert sample_doc[1].rotation == 0  # untouched


def test_full_turn_restores_page_exactly(sample_doc):
    before = sample_doc[0].get_pixmap().samples
    for _ in range(4):
        rotate.rotate_pages(sample_doc, [0], 90)
    assert sample_doc[0].rotation == 0
    assert sample_doc[0].get_pixmap().samples == before


def test_rotate_all_pages_survives_save(sample_doc):
    rotate.rotate_pages(sample_doc, range(len(sample_doc)), -90)
    reopened = pymupdf.open("pdf", sample_doc.tobytes())
    assert [p.rotation for p in reopened] == [270, 270]
    assert reopened[0].get_text() == sample_doc[0].get_text()  # content untouched


def test_rejects_non_right_angles(sample_doc):
    with pytest.raises(ValueError):
        rotate.rotate_pages(sample_doc, [0], 45)
