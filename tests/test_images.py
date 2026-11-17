"""Images & vector figures placed from the Fillable Editor (pdf_toolbox/features/images.py)."""
import io

import pymupdf
import pytest
from PIL import Image, ImageDraw

from pdf_toolbox.features import images


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("imgs")
    from conftest import _photo_pixmap
    pix = _photo_pixmap(600, 450)
    Image.frombytes("RGB", (pix.width, pix.height), pix.samples).resize((2400, 1800)).save(d / "photo.jpg", quality=95)
    photo_alpha = Image.open(d / "photo.jpg").convert("RGBA").resize((1200, 900))
    photo_alpha.putalpha(Image.linear_gradient("L").resize((1200, 900)))
    photo_alpha.save(d / "photo_alpha.png")
    logo = Image.new("RGBA", (400, 200), (0, 0, 0, 0))
    ImageDraw.Draw(logo).rectangle((50, 50, 350, 150), fill=(30, 90, 200, 255))
    logo.save(d / "logo.png")
    # stored 600x300 (left red, right blue); EXIF orientation 6 -> shown 300x600, red on TOP
    exif_img = Image.new("RGB", (600, 300))
    exif_img.paste((255, 0, 0), (0, 0, 300, 300))
    exif_img.paste((0, 0, 255), (300, 0, 600, 300))
    exif = exif_img.getexif()
    exif[0x0112] = 6
    exif_img.save(d / "exif.jpg", exif=exif, quality=95)
    (d / "figure.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="40">'
        '<rect width="60" height="40" fill="#ff0000"/><rect x="60" width="60" height="40" fill="#0000ff"/>'
        '<text x="5" y="30" font-size="20">Fig</text></svg>')
    (d / "not_an_image.png").write_bytes(b"hello")
    return d


def test_load_raster_and_vector(files):
    photo = images.load_image(files / "photo.jpg")
    assert (photo.kind, photo.fmt, photo.width, photo.height, photo.has_alpha) == ("raster", "JPEG", 2400, 1800, False)
    assert images.load_image(files / "photo_alpha.png").has_alpha
    fig = images.load_image(files / "figure.svg")
    assert (fig.kind, fig.width, fig.height) == ("vector", 120, 40)
    webp = images.load_image("testing/image.png")  # a WebP file despite its name
    assert (webp.fmt, webp.width) == ("WEBP", 1280)


def test_exif_orientation_is_applied(files):
    asset = images.load_image(files / "exif.jpg")
    assert (asset.width, asset.height, asset.upright) == (300, 600, False)


def test_rejects_non_images(files):
    with pytest.raises(ValueError, match="not a supported image"):
        images.load_image(files / "not_an_image.png")


def test_compressed_photo_is_much_smaller_and_150dpi(files):
    asset = images.load_image(files / "photo.jpg")
    original = images.encode(asset, 200, 150, images.ORIGINAL)
    compressed = images.encode(asset, 200, 150, images.COMPRESSED)
    assert original.stream == asset.data                       # original: byte for byte
    assert compressed.format == "JPEG" and compressed.size < original.size / 20
    assert compressed.pixels == (417, 313)                      # 200 pt at 150 dpi, aspect kept


def test_compressed_keeps_transparency_as_mask(files):
    enc = images.encode(images.load_image(files / "photo_alpha.png"), 200, 150, images.COMPRESSED)
    assert enc.format == "JPEG" and enc.mask and Image.open(io.BytesIO(enc.mask)).mode == "L"


def test_never_larger_than_original(files):
    for name in ("logo.png", "photo.jpg", "photo_alpha.png", "exif.jpg"):
        asset = images.load_image(files / name)
        for size in ((50, 25), (200, 100), (600, 300)):
            assert images.encode(asset, *size, images.COMPRESSED).size <= images.encode(asset, *size, images.ORIGINAL).size


def test_few_color_graphic_uses_lossless_palette(files):
    asset = images.load_image(files / "logo.png")
    enc = images.encode(asset, 400 * 72 / 150, 200 * 72 / 150, images.COMPRESSED)  # placed at exactly 150 dpi
    assert enc.format in ("PNG (palette)", "PNG")
    decoded = Image.open(io.BytesIO(enc.stream)).convert("RGBA")
    assert decoded.tobytes() == asset.image().convert("RGBA").tobytes()  # lossless


def test_estimate(files):
    est = images.estimate(images.load_image(files / "photo.jpg"), 200, 150)
    assert est["compressed"]["bytes"] < est["original"]["bytes"]
    assert images.estimate(images.load_image(files / "figure.svg"), 100, 50)["vector"] is True


def test_split_items():
    forms, imgs = images.split_items({"0": [{"type": "text"}, {"type": "image"}], "1": [{"type": "image"}]})
    assert forms == {"0": [{"type": "text"}]} and imgs == {"0": [{"type": "image"}], "1": [{"type": "image"}]}


def _page(rotation=0, crop=False, offset=False):
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    if offset:
        doc.xref_set_key(page.xref, "MediaBox", "[50 -30 662 762]")
    doc = pymupdf.open("pdf", doc.tobytes())
    if crop:
        doc[0].set_cropbox(pymupdf.Rect(100, 120, 500, 640))
    doc[0].set_rotation(rotation)
    return doc.tobytes()


def _color_box(pix, rgb, tol=60):
    """Bounding box of the pixels close to `rgb` (scans the raw samples: fast)."""
    data, n, width = pix.samples, pix.n, pix.width
    xs, ys = [], []
    for y in range(pix.height):
        row = data[y * pix.stride: y * pix.stride + width * n]
        hits = [x for x in range(width)
                if abs(row[x * n] - rgb[0]) < tol and abs(row[x * n + 1] - rgb[1]) < tol and abs(row[x * n + 2] - rgb[2]) < tol]
        if hits:
            xs += (hits[0], hits[-1])
            ys.append(y)
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1) if ys else None


@pytest.mark.parametrize("offset", [False, True], ids=["mediabox-at-origin", "offset-mediabox"])
@pytest.mark.parametrize("crop", [False, True], ids=["full", "cropped"])
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_image_appears_where_placed_and_upright(files, rotation, crop, offset):
    asset = images.load_image(files / "exif.jpg")  # shown 300x600: red top half, blue bottom half
    item = {"type": "image", "image_id": "a", "x": 40, "y": 60, "w": 60, "h": 120, "compression": "original"}
    out = images.stamp_images(_page(rotation, crop, offset), {"0": [item]}, {"a": asset})
    pix = pymupdf.open("pdf", out)[0].get_pixmap()
    red, blue = _color_box(pix, (255, 0, 0)), _color_box(pix, (0, 0, 255))
    assert red and blue
    assert abs(red[0] - 40) <= 1 and abs(red[1] - 60) <= 1 and abs(red[2] - 100) <= 1   # top half
    assert abs(blue[1] - 120) <= 2 and abs(blue[3] - 180) <= 1                            # bottom half


@pytest.mark.parametrize("rotation", [0, 90])
def test_vector_figure_stays_vector_and_upright(files, rotation):
    asset = images.load_image(files / "figure.svg")
    item = {"type": "image", "image_id": "f", "x": 40, "y": 60, "w": 120, "h": 40}
    doc = pymupdf.open("pdf", images.stamp_images(_page(rotation), {"0": [item]}, {"f": asset}))
    page = doc[0]
    assert page.get_images() == []                  # no raster image: vector content
    assert "Fig" in page.get_text()                 # text still text
    pix = page.get_pixmap()
    assert _color_box(pix, (255, 0, 0))[0] < _color_box(pix, (0, 0, 255))[0]  # red left of blue


def test_same_image_placed_twice_is_stored_once(files):
    asset = images.load_image(files / "photo.jpg")
    item = {"type": "image", "image_id": "p", "x": 40, "y": 60, "w": 200, "h": 150, "compression": "original"}
    once = images.stamp_images(_page(), {"0": [item]}, {"p": asset})
    twice = images.stamp_images(_page(), {"0": [item, dict(item, y=300)]}, {"p": asset})
    assert len(twice) - len(once) < 2000   # second copy only adds a reference, not the 1 MB image
    placements = pymupdf.open("pdf", twice)[0].get_images()
    assert len(placements) == 2 and len({img[0] for img in placements}) == 1  # 2 uses, 1 image object


def test_missing_asset_is_reported(files):
    with pytest.raises(ValueError, match="no longer available"):
        images.stamp_images(_page(), {"0": [{"type": "image", "image_id": "gone", "x": 0, "y": 0, "w": 10, "h": 10}]}, {})
