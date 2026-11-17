"""JavaScript bridge: exposed to the page as `window.pywebview.api`.

Each public method is called from the front-end and returns a JSON-able dict
with at least {"ok": bool}. Methods here only handle GUI concerns (dialogs,
holding the open document, result/error dicts) and delegate the actual PDF
work to pdf_toolbox.features.

IMPORTANT: pywebview exposes every *public* attribute of this object to
JavaScript (recursing into non-callable attributes). Keep helpers and extra
state private with a leading underscore.
"""
import os
import threading
import uuid

from ..features import auto_detect, compress, crop, document, fillable, images, merge, rotate
from ..features.fields import DEFAULT_STYLE
from . import dialogs


class Api:
    def __init__(self):
        self.window = None
        self.doc = None
        self.pdf_path = None
        # document of the "Edit Pages" view (crop / rotate), kept in memory
        self._edit_doc = None
        self._edit_path = None
        # pywebview runs every JS call in its own thread; PyMuPDF documents are not thread-safe
        self._edit_lock = threading.Lock()
        # images / figures added in the Fillable Editor: image_id -> images.ImageAsset
        self._images = {}
        self._images_lock = threading.Lock()

    # ---- document (features/document.py) --------------------------------

    def open_pdf(self):
        path = dialogs.ask_open_pdf(self.window)
        if path is None:
            return {"ok": False}
        if self.doc:
            self.doc.close()
        self.doc = document.open_document(path)
        self.pdf_path = path
        return {"ok": True, "path": path, "page_count": len(self.doc),
                "field_names": document.existing_field_names(self.doc)}

    def render_page(self, page_index, scale=1.5, fit=None):
        """`fit` = [width, height] of the viewer: render at the scale that fits the page in it."""
        if not document.has_page(self.doc, page_index):
            return {"ok": False}
        page = self.doc[page_index]
        return {"ok": True, **document.render_page(page, page_index, self._scale_for(page, scale, fit))}

    @staticmethod
    def _scale_for(page, scale, fit):
        return document.fit_scale(page, *fit) if fit else scale

    # ---- auto-detect (features/auto_detect.py) ---------------------------

    def auto_detect_page(self, page_index, style=DEFAULT_STYLE):
        if not document.has_page(self.doc, page_index):
            return {"ok": False}
        page = self.doc[page_index]
        return {"ok": True, "fields": auto_detect.detect_fields(page, page_index, style)}

    # ---- fillable export (features/fillable.py) --------------------------

    def save_fillable(self, fields_by_page):
        if not self.pdf_path or not self.doc:
            return {"ok": False, "error": "No PDF loaded"}

        out_path = dialogs.ask_save_pdf(self.window, fillable.default_output_name(self.pdf_path))
        if out_path is None:
            return {"ok": False}

        try:
            self._build_fillable_pdf(self.pdf_path, out_path, fields_by_page)
            return {"ok": True, "path": out_path}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _build_fillable_pdf(self, source_path, target_path, fields_by_page):
        form_fields, placed_images = images.split_items(fields_by_page)
        source = source_path
        if placed_images:  # images go into the page content first, form fields on top
            with open(source_path, "rb") as fp:
                data = fp.read()
            with self._images_lock:
                source = images.stamp_images(data, placed_images, self._images)
        fillable.build_fillable_pdf(source, target_path, form_fields)

    # ---- images & figures in the Fillable Editor (features/images.py) ---------

    def add_image(self):
        path = dialogs.ask_open_image(self.window)
        if path is None:
            return {"ok": False}
        try:
            asset = images.load_image(path)
            mime, data = images.preview(asset)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        image_id = f"img_{uuid.uuid4().hex[:10]}"
        with self._images_lock:
            self._images[image_id] = asset
        return {
            "ok": True,
            "image_id": image_id,
            "name": asset.name,
            "kind": asset.kind,
            "width": asset.width,
            "height": asset.height,
            "file_size": len(asset.data),
            "preview": f"data:{mime};base64,{data}",
        }

    def image_estimate(self, image_id, width, height):
        """Embedded size of an image placed at width x height points, for both modes."""
        with self._images_lock:
            asset = self._images.get(image_id)
            if asset is None:
                return {"ok": False, "error": "Image no longer available"}
            try:
                return {"ok": True, **images.estimate(asset, float(width), float(height))}
            except Exception as e:
                return {"ok": False, "error": str(e)}

    # ---- merge (features/merge.py) ---------------------------------------

    def pick_merge_files(self):
        files = dialogs.ask_open_pdfs(self.window)
        if files is None:
            return {"ok": False}
        return {"ok": True, "files": files}

    def merge_pdfs(self, file_list):
        if not file_list or len(file_list) < merge.MIN_FILES:
            return {"ok": False, "error": f"Need at least {merge.MIN_FILES} files"}

        out_path = dialogs.ask_save_pdf(self.window, merge.DEFAULT_OUTPUT_NAME)
        if out_path is None:
            return {"ok": False}

        try:
            merge.merge_pdfs(file_list, out_path)
            return {"ok": True, "path": out_path}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---- edit pages: crop & rotate (features/crop.py, features/rotate.py) ----

    def edit_open_pdf(self):
        path = dialogs.ask_open_pdf(self.window)  # no lock while the dialog is open
        if path is None:
            return {"ok": False}
        with self._edit_lock:
            try:
                doc = document.open_document_in_memory(path)
            except Exception as e:
                return {"ok": False, "error": str(e)}
            if self._edit_doc:
                self._edit_doc.close()
            self._edit_doc, self._edit_path = doc, path
            return {"ok": True, "path": path, "page_count": len(doc)}

    def edit_render_page(self, page_index, scale=1.5, fit=None):
        with self._edit_lock:
            if not document.has_page(self._edit_doc, page_index):
                return {"ok": False}
            page = self._edit_doc[page_index]
            result = document.render_page(page, page_index, self._scale_for(page, scale, fit))
            result.pop("existing_fields")
            return {
                "ok": True,
                **result,
                "page_width": page.rect.width,
                "page_height": page.rect.height,
                "rotation": page.rotation,
                "cropped": crop.is_cropped(page),
                "page_count": len(self._edit_doc),
            }

    def _edit_pages(self, page_index, all_pages):
        """Page indices an edit applies to, or None if nothing valid is loaded."""
        if not document.has_page(self._edit_doc, page_index):
            return None
        return range(len(self._edit_doc)) if all_pages else [page_index]

    def edit_rotate(self, page_index, angle, all_pages=False):
        with self._edit_lock:
            pages = self._edit_pages(page_index, all_pages)
            if pages is None:
                return {"ok": False, "error": "No PDF loaded"}
            try:
                rotate.rotate_pages(self._edit_doc, pages, angle)
            except Exception as e:
                return {"ok": False, "error": str(e)}
            return {"ok": True, "pages": len(pages)}

    def edit_crop(self, page_index, rect, all_pages=False):
        """`rect` = [x0, y0, x1, y1] in displayed page points (as selected with the mouse)."""
        with self._edit_lock:
            pages = self._edit_pages(page_index, all_pages)
            if pages is None:
                return {"ok": False, "error": "No PDF loaded"}
            try:
                count = crop.crop_pages(self._edit_doc, pages, rect)
            except Exception as e:
                return {"ok": False, "error": str(e)}
            if not count:
                return {"ok": False, "error": f"Selection too small (minimum {crop.MIN_CROP_SIZE:g} pt per side)"}
            return {"ok": True, "pages": count}

    def edit_reset_crop(self, page_index, all_pages=False):
        with self._edit_lock:
            pages = self._edit_pages(page_index, all_pages)
            if pages is None:
                return {"ok": False, "error": "No PDF loaded"}
            for index in pages:
                crop.reset_crop(self._edit_doc[index])
            return {"ok": True, "pages": len(pages)}

    def edit_save(self):
        if not self._edit_doc:
            return {"ok": False, "error": "No PDF loaded"}
        out_path = dialogs.ask_save_pdf(self.window, document.edited_output_name(self._edit_path))
        if out_path is None:
            return {"ok": False}
        with self._edit_lock:
            try:
                document.save_copy(self._edit_doc, out_path)
            except Exception as e:
                return {"ok": False, "error": str(e)}
            return {"ok": True, "path": out_path}

    # ---- compress (features/compress.py) ------------------------------------

    def pick_compress_file(self):
        path = dialogs.ask_open_pdf(self.window)
        if path is None:
            return {"ok": False}
        try:
            size = os.path.getsize(path)
        except OSError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "path": path, "size": size}

    def compress_pdf(self, path, level):
        if level not in compress.LEVELS:
            return {"ok": False, "error": f"Unknown compression level: {level}"}
        if not path or not os.path.isfile(path):
            return {"ok": False, "error": "Choose a PDF file first"}
        out_path = dialogs.ask_save_pdf(self.window, compress.default_output_name(path))
        if out_path is None:
            return {"ok": False}
        try:
            result = compress.compress_pdf(path, out_path, level)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        return {
            "ok": True,
            "path": out_path,
            "original_size": result.original_size,
            "new_size": result.new_size,
            "kept_original": result.kept_original,
        }
