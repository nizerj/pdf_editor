"""Document feature: open a PDF, render its pages, fit them to the view, save copies."""
import base64
import os

import pymupdf

from .fields import DEFAULT_STYLE, make_field

# PDF form-field flag bit 13 (1-based): "Multiline" for text fields.
MULTILINE_FLAG = 4096

# Render scale limits for "fit to page" (1.0 = 72 dpi).
MIN_FIT_SCALE = 0.05
MAX_FIT_SCALE = 6.0


def open_document(path):
    return pymupdf.open(path)


def open_document_in_memory(path):
    """Open a PDF from a full in-memory copy: the file on disk can then be overwritten safely."""
    with open(path, "rb") as fp:
        return pymupdf.open("pdf", fp.read())


def edited_output_name(pdf_path):
    """Suggested file name for a saved edited copy: "<name>_edited.pdf"."""
    return os.path.splitext(os.path.basename(pdf_path))[0] + "_edited.pdf"


def save_copy(doc, path):
    """Write `doc` to `path` (cleaned and compressed); works even if `path` is the source file."""
    data = doc.tobytes(garbage=3, deflate=True)
    with open(path, "wb") as fp:
        fp.write(data)


def fit_scale(page, box_width, box_height):
    """Largest render scale at which `page` (as displayed) fits in a box of CSS pixels."""
    box_width, box_height = float(box_width), float(box_height)
    if box_width <= 0 or box_height <= 0:
        raise ValueError("fit box must have a positive size")
    scale = min(box_width / page.rect.width, box_height / page.rect.height)
    return max(MIN_FIT_SCALE, min(MAX_FIT_SCALE, scale))


def displayed_to_pdf(crop_box, rotation, rect):
    """Convert a rect in *displayed* page coordinates to PDF user space.

    Displayed coordinates are what the editor shows: points, top-left origin, the
    page's CropBox turned clockwise by its /Rotate. `crop_box` is the CropBox in
    PDF user space (x0, y0, x1, y1 with y pointing up), `rotation` is /Rotate.
    Returns (x0, y0, x1, y1) in PDF user space (y up).
    """
    cx0, cy0, cx1, cy1 = (float(v) for v in crop_box)
    rotation = int(rotation) % 360

    def point(u, v):
        if rotation == 0:
            return cx0 + u, cy1 - v
        if rotation == 90:
            return cx0 + v, cy0 + u
        if rotation == 180:
            return cx1 - u, cy0 + v
        if rotation == 270:
            return cx1 - v, cy1 - u
        raise ValueError(f"unsupported page rotation {rotation}")

    (ax, ay), (bx, by) = point(float(rect[0]), float(rect[1])), point(float(rect[2]), float(rect[3]))
    return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)


def pypdf_page_geometry(page):
    """(crop_box, rotation) of a pypdf page, in PDF user space (inherited values resolved)."""
    box = page.cropbox
    return (float(box.left), float(box.bottom), float(box.right), float(box.top)), int(page.rotation or 0) % 360


def has_page(doc, page_index):
    """True if `doc` is loaded and `page_index` is a valid page number."""
    return bool(doc) and 0 <= page_index < len(doc)


def render_page(page, page_index, scale=1.5):
    """Rasterize `page` to a base64 PNG and list the form fields it already has."""
    scale = float(scale)
    mat = pymupdf.Matrix(scale, scale)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img_b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")

    return {
        "image": img_b64,
        "width": pix.width,
        "height": pix.height,
        "scale": scale,
        "existing_fields": extract_existing_fields(page, page_index),
    }


def existing_field_names(doc):
    """Names of the form fields already in `doc` (all pages), sorted."""
    if not getattr(doc, "is_form_pdf", False):
        return []
    names = set()
    for page in doc:
        for widget in page.widgets() or []:
            if widget.field_name:
                names.add(widget.field_name)
    return sorted(names)


def extract_existing_fields(page, page_index):
    """Convert the page's existing AcroForm widgets into editor field dicts."""
    existing = []
    for w in page.widgets() or []:
        r = w.rect
        ftype = "text"
        if w.field_type_string == "CheckBox":
            ftype = "checkbox"
        elif (w.field_flags or 0) & MULTILINE_FLAG:
            ftype = "multiline"
        existing.append(make_field(
            name=w.field_name or f"{ftype}_{page_index+1}",
            ftype=ftype,
            style=DEFAULT_STYLE,
            x=float(r.x0),
            y=float(r.y0),
            w=float(r.width),
            h=float(r.height),
            default=str(w.field_value or ""),
        ))
    return existing
