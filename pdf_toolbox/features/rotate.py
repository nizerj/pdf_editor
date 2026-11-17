"""Rotate feature: turn pages by 90 degrees, clockwise or counter-clockwise.

Rotation only changes the page's /Rotate attribute: content, text and form
fields are untouched, and rotating back restores the original page exactly.
"""
CLOCKWISE = 90
COUNTER_CLOCKWISE = -90


def rotate_pages(doc, page_indices, angle):
    """Rotate the given pages of a PyMuPDF `doc` by `angle` (a multiple of 90, + = clockwise)."""
    angle = int(angle)
    if angle % 90:
        raise ValueError(f"rotation must be a multiple of 90 degrees, got {angle}")
    for index in page_indices:
        page = doc[index]
        page.set_rotation((page.rotation + angle) % 360)
