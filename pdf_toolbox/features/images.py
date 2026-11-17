"""Images feature: place raster images and vector figures (SVG) on PDF pages.

An image file is loaded once (`load_image`) into an ImageAsset; the editor then
places it any number of times as items

    {"type": "image", "image_id", "x", "y", "w", "h", "compression": "compressed" | "original"}

with positions in displayed page coordinates (like form fields). `stamp_images`
draws them into the page content, so they sit under any form fields.

Embedding modes for raster images:
    original    the file as it is (JPEG/PNG kept byte for byte; other formats such
                as WebP/GIF/BMP/TIFF converted losslessly to PNG).
    compressed  resampled to 150 dpi at its placed size (never enlarged) with the
                settings of the "medium" compression level: photos become JPEG
                quality 75 (transparency kept as a separate lossless mask);
                graphics with few colors (logos, diagrams, screenshots) become a
                palette PNG, which is lossless for them. If that is not smaller
                than the original, the original is used.
Vector figures (SVG) always stay vector: sharp at any size, nothing to compress.
"""
import base64
import io
import math
from dataclasses import dataclass, field

import pymupdf
from PIL import Image, ImageChops, ImageOps

from .compress import LEVELS
from .document import displayed_to_pdf, pypdf_page_geometry

COMPRESSED = "compressed"
ORIGINAL = "original"
MODES = (COMPRESSED, ORIGINAL)

TARGET_DPI = LEVELS["medium"].dpi_target        # 150
JPEG_QUALITY = LEVELS["medium"].jpeg_quality    # 75
MAX_PALETTE_COLORS = 256
PREVIEW_MAX_PX = 1000

RASTER_EXTENSIONS = ("png", "jpg", "jpeg", "webp", "gif", "bmp", "tif", "tiff")
VECTOR_EXTENSIONS = ("svg",)
PASSTHROUGH_FORMATS = ("JPEG", "PNG")  # embedded unchanged in "original" mode


@dataclass
class ImageAsset:
    name: str
    data: bytes                 # original file bytes
    kind: str                   # "raster" or "vector"
    width: float                # pixels (raster) or points (vector)
    height: float
    fmt: str = ""               # Pillow format name, or "SVG"
    has_alpha: bool = False
    upright: bool = True        # False if EXIF says the pixels must be rotated/flipped
    vector_pdf: bytes = b""     # vector figures converted to a 1-page PDF
    _image: object = field(default=None, repr=False)  # decoded, upright Pillow image (cached)
    _encoded: dict = field(default_factory=dict, repr=False)  # cached encodings

    def image(self):
        if self._image is None:
            img = Image.open(io.BytesIO(self.data))
            img.load()
            self._image = ImageOps.exif_transpose(img)
        return self._image


@dataclass(frozen=True)
class Encoded:
    stream: bytes
    mask: bytes = None      # separate alpha mask (PNG) for JPEG streams
    format: str = ""        # "JPEG", "PNG", "PNG (palette)", "SVG"
    pixels: tuple = ()

    @property
    def size(self):
        return len(self.stream) + len(self.mask or b"")


def _looks_like_svg(data):
    head = data[:1024].lstrip().lower()
    return head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in data[:4096].lower())


def load_image(path, name=None):
    """Read an image or SVG file. Raises ValueError if it is not a supported image."""
    with open(path, "rb") as fp:
        data = fp.read()
    name = name or str(path).replace("\\", "/").rsplit("/", 1)[-1]
    if _looks_like_svg(data):
        try:
            svg = pymupdf.open(stream=data, filetype="svg")
            rect = svg[0].rect
            return ImageAsset(name, data, "vector", rect.width, rect.height, fmt="SVG",
                              vector_pdf=_compact_pdf(svg.convert_to_pdf()))
        except Exception as e:
            raise ValueError(f"{name}: not a valid SVG figure ({e})") from e
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as e:
        raise ValueError(f"{name}: not a supported image file ({e})") from e
    fmt = img.format or ""
    orientation = img.getexif().get(0x0112, 1)  # EXIF orientation
    upright = ImageOps.exif_transpose(img)
    asset = ImageAsset(name, data, "raster", upright.width, upright.height, fmt=fmt,
                       has_alpha=_has_transparency(upright), upright=orientation in (0, 1))
    asset._image = upright
    return asset


def _compact_pdf(pdf_bytes):
    """Vector figure as a small PDF: fonts subset to the glyphs used (lossless)."""
    doc = pymupdf.open("pdf", pdf_bytes)
    try:
        doc.subset_fonts()
        return doc.tobytes(garbage=4, deflate=True)
    except Exception:
        return pdf_bytes  # subsetting is an optimisation only
    finally:
        doc.close()


def _has_transparency(img):
    if img.mode in ("RGBA", "LA", "PA"):
        return img.getchannel("A").getextrema()[0] < 255
    return img.mode == "P" and "transparency" in img.info


def preview(asset, max_px=PREVIEW_MAX_PX):
    """(mime type, base64 data) of a small rendering for the editor."""
    if asset.kind == "vector":
        page = pymupdf.open("pdf", asset.vector_pdf)[0]
        zoom = min(4.0, max_px / max(page.rect.width, page.rect.height))
        return "image/png", base64.b64encode(page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=True).tobytes("png")).decode()
    img = asset.image().copy()
    img.thumbnail((max_px, max_px))
    buf = io.BytesIO()
    if asset.has_alpha or img.mode in ("P", "1"):
        img.convert("RGBA").save(buf, "PNG")
        return "image/png", base64.b64encode(buf.getvalue()).decode()
    img.convert("RGB").save(buf, "JPEG", quality=85)
    return "image/jpeg", base64.b64encode(buf.getvalue()).decode()


# ---- encoding ------------------------------------------------------------------------

def _png(img, palette=False):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return Encoded(buf.getvalue(), format="PNG (palette)" if palette else "PNG", pixels=img.size)


def _original(asset):
    if asset.fmt in PASSTHROUGH_FORMATS and asset.upright:
        return Encoded(asset.data, format=asset.fmt, pixels=(asset.width, asset.height))
    img = asset.image()
    keep = "RGBA" if asset.has_alpha else ("L" if img.mode in ("L", "1") else "RGB")
    return _png(img.convert(keep))


def _exact_palette(img):
    """Palette version of `img` if it has <= 256 colors and converts exactly, else None."""
    rgba = img.convert("RGBA")
    if rgba.getcolors(MAX_PALETTE_COLORS) is None:
        return None
    if rgba.getchannel("A").getextrema()[0] == 255:  # fully opaque
        rgb = rgba.convert("RGB")
        pal = rgb.convert("P", palette=Image.Palette.ADAPTIVE, colors=MAX_PALETTE_COLORS)
        exact = ImageChops.difference(pal.convert("RGB"), rgb).getbbox() is None
    else:
        pal = rgba.quantize(colors=MAX_PALETTE_COLORS, method=Image.Quantize.FASTOCTREE)
        exact = ImageChops.difference(pal.convert("RGBA"), rgba).getbbox() is None
    return pal if exact else None


def _compressed(asset, box_w_pt, box_h_pt):
    img = asset.image()
    # pixels needed for TARGET_DPI at the placed size; keep the source aspect, never enlarge
    need_w = box_w_pt / 72.0 * TARGET_DPI
    need_h = box_h_pt / 72.0 * TARGET_DPI
    factor = min(1.0, max(need_w / img.width, need_h / img.height))
    if factor < 1.0:
        size = (max(1, math.ceil(img.width * factor)), max(1, math.ceil(img.height * factor)))
        img = img.resize(size, Image.Resampling.LANCZOS)

    palette = _exact_palette(img)
    if palette is not None:  # logo / diagram / screenshot: lossless and small
        return _png(palette, palette=True)

    color = img.convert("L") if img.mode in ("L", "LA", "1", "I", "I;16") else img.convert("RGB")
    buf = io.BytesIO()
    color.save(buf, "JPEG", quality=JPEG_QUALITY, optimize=True)
    mask = None
    if asset.has_alpha:
        alpha = io.BytesIO()
        img.convert("RGBA").getchannel("A").save(alpha, "PNG", optimize=True)
        mask = alpha.getvalue()
    return Encoded(buf.getvalue(), mask=mask, format="JPEG", pixels=img.size)


def encode(asset, box_w_pt, box_h_pt, mode=COMPRESSED):
    """How a raster asset is embedded when placed in a box of the given size (points)."""
    if asset.kind == "vector":
        return Encoded(asset.vector_pdf, format="SVG")
    if mode not in MODES:
        raise ValueError(f"unknown image mode {mode!r}; choose from {', '.join(MODES)}")
    key = (mode, round(float(box_w_pt)), round(float(box_h_pt))) if mode == COMPRESSED else (mode,)
    if key not in asset._encoded:
        asset._encoded[key] = _encode_uncached(asset, float(box_w_pt), float(box_h_pt), mode)
    return asset._encoded[key]


def _encode_uncached(asset, box_w_pt, box_h_pt, mode):
    if mode == ORIGINAL:
        return encode_original(asset)
    compressed = _compressed(asset, box_w_pt, box_h_pt)
    if asset.fmt in PASSTHROUGH_FORMATS and asset.upright:
        original_size = len(asset.data)  # known without encoding anything
    elif tuple(compressed.pixels) == (asset.width, asset.height):
        original_size = encode_original(asset).size  # same resolution: worth comparing
    else:
        return compressed  # downsampled photo vs. a lossless full-size conversion
    return compressed if compressed.size < original_size else encode_original(asset)


def encode_original(asset):
    if (ORIGINAL,) not in asset._encoded:
        asset._encoded[(ORIGINAL,)] = _original(asset)
    return asset._encoded[(ORIGINAL,)]


def estimate(asset, box_w_pt, box_h_pt):
    """Embedded size and format for both modes, for the editor's properties panel."""
    if asset.kind == "vector":
        return {"vector": True, "bytes": len(asset.vector_pdf)}
    result = {"vector": False}
    for mode in MODES:
        enc = encode(asset, box_w_pt, box_h_pt, mode)
        result[mode] = {"bytes": enc.size, "format": enc.format, "pixels": list(enc.pixels)}
    return result


# ---- placing on pages ------------------------------------------------------------------

def split_items(fields_by_page):
    """Separate image items from form fields: (form_fields_by_page, images_by_page)."""
    forms, images = {}, {}
    for page, items in (fields_by_page or {}).items():
        for item in items or []:
            target = images if item.get("type") == "image" else forms
            target.setdefault(page, []).append(item)
    return forms, images


def stamp_images(source_data, images_by_page, assets):
    """Return PDF bytes of `source_data` with the image items drawn onto their pages."""
    from pypdf import PdfReader  # geometry with inherited CropBox / Rotate resolved

    reader = PdfReader(io.BytesIO(source_data))
    doc = pymupdf.open("pdf", source_data)
    placed = {}  # (asset id, encoding) -> image xref: copies of an image are stored once
    try:
        for page_key, items in images_by_page.items():
            page_no = int(page_key)
            if not 0 <= page_no < len(doc):
                continue
            page = doc[page_no]
            crop_box, rotation = pypdf_page_geometry(reader.pages[page_no])
            for item in items:
                asset = assets.get(item.get("image_id"))
                if asset is None:
                    raise ValueError(f"image {item.get('name') or item.get('image_id')!r} is no longer available")
                x, y = float(item["x"]), float(item["y"])
                w, h = max(1.0, float(item["w"])), max(1.0, float(item["h"]))
                rect = pymupdf.Rect(displayed_to_pdf(crop_box, rotation, (x, y, x + w, y + h))) * page.transformation_matrix
                rect.normalize()
                if asset.kind == "vector":
                    figure = pymupdf.open("pdf", asset.vector_pdf)
                    page.show_pdf_page(rect, figure, 0, keep_proportion=False, rotate=rotation)
                else:
                    enc = encode(asset, w, h, item.get("compression", COMPRESSED))
                    key = (id(asset), id(enc))
                    if key in placed:
                        page.insert_image(rect, xref=placed[key], keep_proportion=False, rotate=rotation)
                    else:
                        placed[key] = page.insert_image(rect, stream=enc.stream, mask=enc.mask,
                                                        keep_proportion=False, rotate=rotation)
        return doc.tobytes(garbage=1, deflate=True)
    finally:
        doc.close()
