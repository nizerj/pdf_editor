"""Shared fixtures: paths to the sample PDFs in testing/, and a fake pywebview window."""
import os

import pymupdf
import pytest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF_DIR = os.path.join(PROJECT_DIR, "testing")


@pytest.fixture
def sample_pdf():
    return os.path.join(PDF_DIR, "test_sample.pdf")


@pytest.fixture
def merge_pdf():
    return os.path.join(PDF_DIR, "test_to_merge.pdf")


@pytest.fixture
def double_spread_pdf():
    return os.path.join(PDF_DIR, "test_double_spread.pdf")


@pytest.fixture
def large_size_pdf():
    return os.path.join(PDF_DIR, "test_large_size.pdf")


@pytest.fixture
def sample_doc(sample_pdf):
    doc = pymupdf.open(sample_pdf)
    yield doc
    doc.close()


class FakeWindow:
    """Stands in for a pywebview window: answers file dialogs from a queue."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def create_file_dialog(self, mode, **kwargs):
        self.calls.append((mode, kwargs))
        return self.answers.pop(0)


@pytest.fixture
def fake_window():
    return FakeWindow


def _photo_pixmap(width, height, seed=1):
    """Deterministic photo-like image (gradients + noise): compresses like a real photo."""
    import random
    rnd = random.Random(seed)
    noise = bytes(rnd.randrange(0, 40) for _ in range(4096))
    rows = []
    for y in range(height):
        row = bytearray(3 * width)
        for x in range(width):
            row[3 * x] = x * 255 // width
            row[3 * x + 1] = y * 255 // height
            row[3 * x + 2] = (x + y) * 255 // (width + height)
        off = (y * 131) % 4096
        for i in range(0, 3 * width, 7):
            row[i] = min(255, row[i] + noise[(off + i) % 4096])
        rows.append(bytes(row))
    return pymupdf.Pixmap(pymupdf.csRGB, width, height, b"".join(rows), False)


@pytest.fixture(scope="session")
def photo_pdf(tmp_path_factory):
    """2-page PDF with text and a high-resolution photo-like image on each page."""
    path = tmp_path_factory.mktemp("photo") / "photo.pdf"
    pix = _photo_pixmap(800, 600)
    doc = pymupdf.open()
    for i in range(2):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {i + 1} text stays text", fontsize=14)
        page.insert_image(pymupdf.Rect(72, 100, 272 + 100 * i, 250 + 75 * i), pixmap=pix)
    doc.save(path)
    return str(path)
