"""Form-field data model shared by the features and the GUI.

A field is a plain dict (it travels to/from JavaScript as JSON)::

    {"id", "name", "type", "style", "x", "y", "w", "h", "default"}

Coordinates are PDF points with a top-left origin, as the page is displayed
(after its rotation / crop); exports convert them per page.

Boxes with the same name and type are one field with several widgets in the
exported PDF (multi-filling, see fillable.py).

The editor also keeps images in the same lists (placed by features/images.py):

    {"id", "name", "type": "image", "image_id", "compression", "x", "y", "w", "h"}
"""
import uuid

# Field types understood by the editor and the fillable-PDF builder.
FIELD_TYPES = ("text", "multiline", "checkbox")
IMAGE_TYPE = "image"  # not a form field: drawn into the page content

# Visual presets for the generated form widgets (see fillable.get_style_params).
STYLES = ("blue", "discrete", "plain", "invisible")
DEFAULT_STYLE = "blue"


def new_field_id():
    """Short random id used by the front-end to track a field."""
    return f"f_{uuid.uuid4().hex[:7]}"


def make_field(name, ftype, style, x, y, w, h, default=""):
    return {
        "id": new_field_id(),
        "name": name,
        "type": ftype,
        "style": style,
        "x": x,
        "y": y,
        "w": w,
        "h": h,
        "default": default,
    }
