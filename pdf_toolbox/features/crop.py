"""Crop feature: cut pages down to a rectangle selected on screen.

The selection arrives in *displayed* page coordinates: points, top-left origin,
as the page is shown (i.e. after its rotation and any earlier crop) - exactly
what the editor's mouse selection produces. It is converted to the page's
unrotated coordinates and written as the new /CropBox, so cropping is
non-destructive: reset_crop() brings the full page back.
"""
import pymupdf

MIN_CROP_SIZE = 10.0  # points; smaller selections are rejected


def _displayed_to_cropbox(page, rect):
    """Convert a rect in displayed coordinates to an absolute, unrotated CropBox rect."""
    shown = pymupdf.Rect(rect) & page.rect  # clamp to the visible page
    if shown.is_empty or shown.width < MIN_CROP_SIZE or shown.height < MIN_CROP_SIZE:
        return None
    unrotated = shown * page.derotation_matrix  # relative to the current crop box
    unrotated.normalize()
    box = unrotated + (page.cropbox.x0, page.cropbox.y0, page.cropbox.x0, page.cropbox.y0)
    return box & page.mediabox


def crop_page(page, rect):
    """Crop `page` to `rect` (displayed coordinates). Returns False if the area is too small."""
    box = _displayed_to_cropbox(page, rect)
    if box is None or box.is_empty:
        return False
    page.set_cropbox(box)
    return True


def crop_pages(doc, page_indices, rect):
    """Crop several pages to the same displayed rect. Returns the number of pages cropped."""
    return sum(1 for index in page_indices if crop_page(doc[index], rect))


def reset_crop(page):
    """Show the full page again (CropBox = MediaBox)."""
    page.set_cropbox(page.mediabox)


def is_cropped(page):
    return page.cropbox != page.mediabox
