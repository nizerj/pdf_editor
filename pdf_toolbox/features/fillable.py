"""Fillable-PDF feature: turn editor fields into a real AcroForm PDF.

The form widgets are drawn with reportlab on a transparent overlay document
(one overlay page per source page), which is then merged onto the source PDF
with pypdf; finally the AcroForm dictionary is rebuilt to reference every
field on every page.

Field positions come in *displayed* page coordinates (what the editor shows),
so they are converted to PDF user space per page: this keeps fields in place
on rotated and cropped pages.

Multi-filling: boxes with the same name and the same type become ONE field with
several widgets (a parent field with /Kids), so filling any of them fills all
of them in every PDF viewer. Same name but a different type (e.g. a checkbox
named like a text box) cannot share a value: such boxes get a unique name.
When linked boxes sit on different pages, /NeedAppearances is set so viewers
also redraw the copies on pages that were not open while the user typed.
"""
import io
import os

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, BooleanObject, DictionaryObject, NameObject, NumberObject
from reportlab.lib.colors import Color
from reportlab.pdfgen import canvas

from .document import displayed_to_pdf, pypdf_page_geometry
from .fields import DEFAULT_STYLE

# Default-value strings that mean "checkbox is checked" (case-insensitive).
CHECKED_VALUES = ("true", "1", "yes", "checked", "on", "x")
MIN_FIELD_SIZE = 4.0
FONT_SIZE = 11
TEXT_COLOR = Color(0, 0, 0)

# Keys that belong to the field (shared by linked widgets) rather than to each widget.
FIELD_KEYS = ("/FT", "/T", "/V", "/DV", "/Ff", "/MaxLen")
_TEMP_PREFIX = "__pdftoolbox_widget_"


def default_output_name(pdf_path):
    """Suggested file name for the exported PDF: "<name>_fillable.pdf"."""
    return os.path.splitext(os.path.basename(pdf_path))[0] + "_fillable.pdf"


def get_style_params(style_name):
    """Return (fill_color, border_color, border_width, force_border) for a style."""
    if style_name == "discrete":
        return Color(0.90, 0.91, 0.94), None, 0, False
    if style_name == "plain":
        return None, Color(0.18, 0.18, 0.18), 1, True
    if style_name == "invisible":
        return None, None, 0, False
    # "blue" and any unknown style
    return Color(0.93, 0.96, 1.0), Color(0.30, 0.42, 0.60), 1, True


def build_fillable_pdf(source, target_path, fields_by_page):
    """Write `source` + form fields to `target_path`.

    `source` is a path or PDF bytes. `fields_by_page` maps page index (str or
    int) -> list of field dicts.
    """
    fields_by_page = fields_by_page or {}
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    base_reader = PdfReader(source)
    overlay_buf, names = _draw_overlay(base_reader, fields_by_page)
    overlay_reader = PdfReader(overlay_buf)
    writer = _merge_overlay(base_reader, overlay_reader, names)

    # serialize fully before touching the target file
    out_buf = io.BytesIO()
    writer.write(out_buf)
    out_buf.seek(0)
    with open(target_path, "wb") as fp:
        fp.write(out_buf.getvalue())


def _unique_name(raw_name, used_names):
    fname = raw_name
    counter = 2
    while fname in used_names:
        fname = f"{raw_name}_{counter}"
        counter += 1
    used_names.add(fname)
    return fname


class _Names:
    """Final field name of every widget, and which names are shared (linked)."""

    def __init__(self):
        self.used = set()       # every final field name
        self.types = {}         # final name -> field type
        self.by_temp = {}       # reportlab temporary widget name -> (final name, page rotation)

    def assign(self, raw_name, ftype):
        """Final name for a new widget: linked if the name+type exists, unique otherwise."""
        if self.types.get(raw_name) == ftype:
            return raw_name  # same name, same type -> same field (multi-fill)
        name = _unique_name(raw_name, self.used)
        self.types[name] = ftype
        return name

    def add_widget(self, final_name, rotation):
        temp = f"{_TEMP_PREFIX}{len(self.by_temp)}"
        self.by_temp[temp] = (final_name, rotation)
        return temp


def _draw_overlay(base_reader, fields_by_page):
    """Render all widgets into an in-memory PDF with the same page sizes."""
    overlay_buf = io.BytesIO()
    rl_canvas = canvas.Canvas(overlay_buf)
    form = rl_canvas.acroForm
    names = _Names()

    for p_idx, page in enumerate(base_reader.pages):
        pw = float(page.mediabox.width)
        ph = float(page.mediabox.height)
        rl_canvas.setPageSize((pw, ph))
        rl_canvas.drawString(0, 0, "")
        crop_box, rotation = pypdf_page_geometry(page)

        p_fields = fields_by_page.get(str(p_idx)) or fields_by_page.get(p_idx) or []
        for f in p_fields:
            raw_name = (f.get("name") or f"field_{p_idx}_{len(names.used)}").strip()
            fname = names.assign(raw_name, f.get("type", "text"))
            temp = names.add_widget(fname, rotation)
            _add_widget(form, f, temp, crop_box, rotation)

        rl_canvas.showPage()

    rl_canvas.save()
    overlay_buf.seek(0)
    return overlay_buf, names


def _add_widget(form, f, widget_name, crop_box, rotation):
    x = float(f["x"])
    w = max(MIN_FIELD_SIZE, float(f["w"]))
    h = max(MIN_FIELD_SIZE, float(f["h"]))
    y = float(f["y"])
    # displayed (top-left origin, as in the editor) -> PDF user space of this page
    x0, y0, x1, y1 = displayed_to_pdf(crop_box, rotation, (x, y, x + w, y + h))
    ftype = f.get("type", "text")
    style_name = f.get("style", DEFAULT_STYLE)
    default_val = str(f.get("default") or "")
    fill_c, border_c, border_w, force_b = get_style_params(style_name)

    if ftype == "checkbox":
        size = max(4, int(round(min(w, h))))
        checked = default_val.lower() in CHECKED_VALUES
        form.checkbox(
            name=widget_name,
            x=x0,
            y=y0,
            size=size,
            checked=checked,
            buttonStyle="cross",
            borderWidth=border_w,
            fillColor=fill_c,
            borderColor=border_c,
            textColor=TEXT_COLOR,
            forceBorder=force_b,
        )
    else:
        flags = "multiline" if ftype == "multiline" else ""
        form.textfield(
            name=widget_name,
            value=default_val,
            x=x0,
            y=y0,
            width=x1 - x0,
            height=y1 - y0,
            fieldFlags=flags,
            fontSize=FONT_SIZE,
            maxlen=None,
            borderWidth=border_w,
            fillColor=fill_c,
            borderColor=border_c,
            textColor=TEXT_COLOR,
            forceBorder=force_b,
        )


def _merge_overlay(base_reader, overlay_reader, names):
    """Stamp overlay pages onto the source, name/link the widgets, rebuild /AcroForm."""
    writer = PdfWriter(clone_from=base_reader)
    for i in range(len(writer.pages)):
        writer.pages[i].merge_page(overlay_reader.pages[i])

    if "/AcroForm" in overlay_reader.trailer["/Root"]:
        spans_pages = _name_and_link_widgets(writer, names)
        acro = overlay_reader.trailer["/Root"]["/AcroForm"].clone(writer)
        acro[NameObject("/Fields")] = _top_level_fields(writer)
        if spans_pages:
            acro[NameObject("/NeedAppearances")] = BooleanObject(True)
        writer._root_object[NameObject("/AcroForm")] = acro
    return writer


def _name_and_link_widgets(writer, names):
    """Give our widgets their final names; widgets sharing a name become kids of one field.

    Returns True if some linked field has widgets on more than one page.
    """
    groups = {}  # final name -> [widget refs], in page order
    pages_of = {}  # final name -> set of page numbers
    for page_no, page in enumerate(writer.pages):
        for annot_ref in page.get("/Annots", []):
            annot = annot_ref.get_object()
            temp = annot.get("/T")
            if annot.get("/Subtype") == "/Widget" and temp in names.by_temp:
                final_name, rotation = names.by_temp[temp]
                if rotation:  # tell viewers to draw the field upright on a rotated page
                    mk = annot.get("/MK") or DictionaryObject()
                    mk[NameObject("/R")] = NumberObject(rotation)
                    annot[NameObject("/MK")] = mk
                groups.setdefault(final_name, []).append(annot_ref)
                pages_of.setdefault(final_name, set()).add(page_no)

    for final_name, refs in groups.items():
        first = refs[0].get_object()
        if len(refs) == 1:
            first[NameObject("/T")] = type(first["/T"])(final_name)
            continue
        parent = DictionaryObject()
        for key in FIELD_KEYS:
            if key in first:
                parent[NameObject(key)] = first[key]
        parent[NameObject("/T")] = type(first["/T"])(final_name)
        parent[NameObject("/Kids")] = ArrayObject(refs)
        parent_ref = writer._add_object(parent)
        for ref in refs:
            kid = ref.get_object()
            for key in FIELD_KEYS:
                if key in kid:
                    del kid[key]
            kid[NameObject("/Parent")] = parent_ref
    return any(len(pages) > 1 for pages in pages_of.values())


def _top_level_fields(writer):
    """/Fields entries: the root field of every widget, each once, in page order."""
    fields = ArrayObject()
    seen = set()
    for page in writer.pages:
        for annot_ref in page.get("/Annots", []):
            annot = annot_ref.get_object()
            if annot.get("/Subtype") != "/Widget":
                continue
            ref = annot_ref
            while "/Parent" in ref.get_object():
                ref = ref.get_object().raw_get("/Parent")
            key = (ref.idnum, ref.generation) if hasattr(ref, "idnum") else id(ref)
            if key not in seen:
                seen.add(key)
                fields.append(ref)
    return fields
