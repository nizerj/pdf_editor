"""Compress feature: make PDFs smaller, at three levels.

    light   lossless: drop unused objects, recompress all streams, pack objects
            into object streams. Looks exactly the same.
    medium  + images above 200 dpi downsampled to 150 dpi (JPEG quality 75),
            + embedded fonts subset to the glyphs actually used.
    high    + images above 110 dpi downsampled to 96 dpi (JPEG quality 50),
            + fonts subset. Smallest; photos visibly lose detail.

Text and vector graphics are never rasterized. Font subsetting keeps only the
glyphs in use, so text typed later into a form field that uses an embedded
font may miss characters - use "light" for forms that will still be filled.
If the result would not be smaller than the input, the input is kept as is.
"""
import os
from dataclasses import dataclass

import pymupdf


@dataclass(frozen=True)
class Level:
    label: str
    dpi_threshold: int = 0   # images above this effective dpi are resampled (0 = never)
    dpi_target: int = 0
    jpeg_quality: int = 0
    subset_fonts: bool = False


LEVELS = {
    "light": Level("Light"),
    "medium": Level("Medium", dpi_threshold=200, dpi_target=150, jpeg_quality=75, subset_fonts=True),
    "high": Level("High", dpi_threshold=110, dpi_target=96, jpeg_quality=50, subset_fonts=True),
}
DEFAULT_LEVEL = "medium"

SAVE_OPTIONS = dict(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, clean=True, use_objstms=1)


@dataclass(frozen=True)
class CompressResult:
    original_size: int
    new_size: int
    kept_original: bool  # True if compressing could not make the file smaller


def default_output_name(pdf_path):
    return os.path.splitext(os.path.basename(pdf_path))[0] + "_compressed.pdf"


def _lossless(data):
    doc = pymupdf.open("pdf", data)
    try:
        return doc.tobytes(**SAVE_OPTIONS)
    finally:
        doc.close()


def _lossy(data, level):
    doc = pymupdf.open("pdf", data)
    try:
        if level.dpi_threshold:
            doc.rewrite_images(
                dpi_threshold=level.dpi_threshold,
                dpi_target=level.dpi_target,
                quality=level.jpeg_quality,
            )
        if level.subset_fonts:
            doc.subset_fonts()
        return doc.tobytes(**SAVE_OPTIONS)
    finally:
        doc.close()


def compress_bytes(data, level_name):
    """Return the smallest PDF bytes achievable for `data` at `level_name`."""
    if level_name not in LEVELS:
        raise ValueError(f"unknown compression level {level_name!r}; choose from {', '.join(LEVELS)}")
    level = LEVELS[level_name]
    candidates = [data, _lossless(data)]
    if level.dpi_threshold or level.subset_fonts:
        candidates.append(_lossy(data, level))
    return min(candidates, key=len)


def compress_pdf(source_path, target_path, level_name=DEFAULT_LEVEL):
    """Compress `source_path` into `target_path` (may be the same file)."""
    with open(source_path, "rb") as fp:
        data = fp.read()
    result = compress_bytes(data, level_name)
    # written only after compression succeeded, so a failure never truncates the target
    with open(target_path, "wb") as fp:
        fp.write(result)
    return CompressResult(len(data), len(result), kept_original=result is data)
