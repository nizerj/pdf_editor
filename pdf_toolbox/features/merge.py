"""Merge feature: concatenate several PDFs, in order, into one file."""
from pypdf import PdfWriter

MIN_FILES = 2
DEFAULT_OUTPUT_NAME = "merged.pdf"


def merge_pdfs(file_list, out_path):
    """Append every PDF in `file_list` (in order) and write the result to `out_path`."""
    writer = PdfWriter()
    for pdf_file in file_list:
        writer.append(pdf_file)
    with open(out_path, "wb") as fp:
        writer.write(fp)
