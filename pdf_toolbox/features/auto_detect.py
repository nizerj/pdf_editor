"""Auto-detect feature: guess form fields from a page's vector drawings and text.

Heuristics, in order, for every drawing rectangle:
  * small square (6-26pt)          -> checkbox   ("check_<page>_<n>")
  * wide, 12-34pt tall box         -> text input ("text_<page>_<n>")
  * wide, 34-240pt tall box        -> multiline  ("area_<page>_<n>")
  * wide, <=3pt tall line          -> text input sitting on the line ("line_<page>_<n>")
Then every text word containing "____" becomes a text input ("text_<page>_<n>").
Candidates overlapping an already detected box by more than 45% are skipped.
"""
from .fields import DEFAULT_STYLE, make_field

DUPLICATE_OVERLAP = 0.45
UNDERLINE_FIELD_HEIGHT = 18.0
UNDERSCORE_MIN_HEIGHT = 16.0


def _is_duplicate(box, seen_rects):
    rx0, ry0, rx1, ry1 = box
    for sx0, sy0, sx1, sy1 in seen_rects:
        ix0, iy0 = max(rx0, sx0), max(ry0, sy0)
        ix1, iy1 = min(rx1, sx1), min(ry1, sy1)
        if ix1 > ix0 and iy1 > iy0:
            inter = (ix1 - ix0) * (iy1 - iy0)
            area = max(1.0, (rx1 - rx0) * (ry1 - ry0))
            if inter / area > DUPLICATE_OVERLAP:
                return True
    return False


def detect_fields(page, page_index, style=DEFAULT_STYLE):
    """Return a list of field dicts detected on a PyMuPDF `page`."""
    detected = []
    seen_rects = []

    def add(prefix, ftype, box, x, y, w, h):
        if _is_duplicate(box, seen_rects):
            return
        seen_rects.append(box)
        detected.append(make_field(
            name=f"{prefix}_{page_index+1}_{len(detected) + 1}",
            ftype=ftype,
            style=style,
            x=x,
            y=y,
            w=w,
            h=h,
        ))

    for d in page.get_drawings():
        r = d.get("rect")
        if not r:
            continue
        w = float(r.width)
        h = float(r.height)

        # skip page-sized frames / backgrounds
        if w > page.rect.width * 0.9 and h > page.rect.height * 0.9:
            continue

        box = (r.x0, r.y0, r.x1, r.y1)
        if 6 <= w <= 26 and 6 <= h <= 26 and 0.75 <= (w / max(h, 0.1)) <= 1.35:
            add("check", "checkbox", box, float(r.x0), float(r.y0), w, h)
        elif w >= 45 and 12 <= h <= 34:
            add("text", "text", box, float(r.x0), float(r.y0), w, h)
        elif w >= 60 and 34 < h <= 240:
            add("area", "multiline", box, float(r.x0), float(r.y0), w, h)
        elif w >= 45 and h <= 3.0:
            # underline: put a text box of fixed height just above the line
            bx0, by0, bx1, by1 = (
                float(r.x0),
                max(0.0, float(r.y1) - UNDERLINE_FIELD_HEIGHT),
                float(r.x1),
                float(r.y1),
            )
            add("line", "text", (bx0, by0, bx1, by1), bx0, by0, bx1 - bx0, UNDERLINE_FIELD_HEIGHT)

    # catch underscore runs like ______ in plain text forms
    for word in page.get_text("words"):
        wx0, wy0, wx1, wy1, text = word[:5]
        if "____" in text and (wx1 - wx0) >= 35:
            add(
                "text", "text", (wx0, wy0, wx1, wy1),
                float(wx0), float(wy0), float(wx1 - wx0), float(max(UNDERSCORE_MIN_HEIGHT, wy1 - wy0)),
            )

    return detected
