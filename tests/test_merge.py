import pypdf
import pytest

from pdf_toolbox.features import merge


def test_merge_keeps_order(sample_pdf, merge_pdf, double_spread_pdf, tmp_path):
    out = tmp_path / "merged.pdf"
    merge.merge_pdfs([merge_pdf, sample_pdf, double_spread_pdf], out)
    widths = [float(p.mediabox.width) for p in pypdf.PdfReader(out).pages]
    expected = [float(p.mediabox.width) for f in (merge_pdf, sample_pdf, double_spread_pdf)
                for p in pypdf.PdfReader(f).pages]
    assert widths == expected
    assert len(widths) == 4


def test_merge_missing_input_raises_without_output(sample_pdf, tmp_path):
    out = tmp_path / "merged.pdf"
    with pytest.raises(FileNotFoundError):
        merge.merge_pdfs([sample_pdf, tmp_path / "missing.pdf"], out)
    assert not out.exists()
