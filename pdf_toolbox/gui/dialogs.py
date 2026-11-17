"""Native file dialogs (pywebview), normalized across pywebview versions.

Every helper returns None when the user cancels.
"""
import webview

PDF_FILE_TYPES = ("PDF Files (*.pdf)", "All files (*.*)")
IMAGE_FILE_TYPES = (
    "Images and figures (*.png;*.jpg;*.jpeg;*.webp;*.gif;*.bmp;*.tif;*.tiff;*.svg)",
    "All files (*.*)",
)


def _mode(kind):
    """`kind` is "OPEN" or "SAVE". pywebview >= 5 has FileDialog, older uses *_DIALOG."""
    dialog_type = getattr(webview, "FileDialog", None)
    return getattr(dialog_type, kind) if dialog_type else getattr(webview, f"{kind}_DIALOG")


def ask_open_pdf(window):
    """Ask for one PDF to open. Returns its path or None."""
    result = window.create_file_dialog(
        _mode("OPEN"),
        allow_multiple=False,
        file_types=PDF_FILE_TYPES,
    )
    if not result:
        return None
    return result[0] if isinstance(result, (list, tuple)) else result


def ask_open_pdfs(window):
    """Ask for one or more PDFs. Returns a list of paths or None."""
    result = window.create_file_dialog(
        _mode("OPEN"),
        allow_multiple=True,
        file_types=PDF_FILE_TYPES,
    )
    if not result:
        return None
    return list(result) if isinstance(result, (list, tuple)) else [result]


def ask_save_pdf(window, default_name):
    """Ask where to save a PDF. Returns a path ending in .pdf, or None."""
    out_path = window.create_file_dialog(
        _mode("SAVE"),
        save_filename=default_name,
        file_types=PDF_FILE_TYPES,
    )
    if not out_path:
        return None
    if isinstance(out_path, (list, tuple)):
        out_path = out_path[0]
    if not out_path.lower().endswith(".pdf"):
        out_path += ".pdf"
    return out_path


def ask_open_image(window):
    """Ask for an image or SVG figure. Returns its path or None."""
    result = window.create_file_dialog(
        _mode("OPEN"),
        allow_multiple=False,
        file_types=IMAGE_FILE_TYPES,
    )
    if not result:
        return None
    return result[0] if isinstance(result, (list, tuple)) else result
