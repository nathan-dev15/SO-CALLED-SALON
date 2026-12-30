"""Unit tests for the common file-validation module (app.core.file_validation).

Covers the acceptance matrix: valid JPEG/PNG/PDF, over 5 MiB, exactly 5 MiB,
empty, a PDF renamed to .jpg, a PNG declared as JPEG, a corrupt image, and an
image over 40 megapixels. Authorization ("another user's file") and the
upload-then-download round trip are route-level and live in their own tests.
"""

from io import BytesIO

import pytest
from PIL import Image

from app.core import file_validation as fv
from app.core.errors import AppError

# ---------------------------------------------------------------------------
# Helpers that build real bytes
# ---------------------------------------------------------------------------


def _image_bytes(fmt: str, size=(10, 10), mode="RGB") -> bytes:
    buffer = BytesIO()
    Image.new(mode, size).save(buffer, format=fmt)
    return buffer.getvalue()


def _jpeg() -> bytes:
    return _image_bytes("JPEG")


def _png() -> bytes:
    return _image_bytes("PNG")


def _pdf(body: bytes = b"") -> bytes:
    return b"%PDF-1.4\n" + body + b"\n%%EOF"


def _pdf_of_exact_size(total: int) -> bytes:
    head, tail = b"%PDF-1.4\n", b"\n%%EOF"
    return head + b"0" * (total - len(head) - len(tail)) + tail


# ---------------------------------------------------------------------------
# validate_declared — cheap metadata checks (presign stage)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "filename, content_type, ext",
    [
        ("photo.jpg", "image/jpeg", "jpg"),
        ("photo.JPEG", "image/jpeg", "jpg"),
        ("photo.png", "image/png", "png"),
        ("doc.pdf", "application/pdf", "pdf"),
        ("photo.jpg", "image/jpeg; charset=binary", "jpg"),
    ],
)
def test_declared_accepts_allowed_types(filename, content_type, ext):
    result = fv.validate_declared(filename=filename, content_type=content_type, size=1024)
    assert result.kind.ext == ext
    assert result.size == 1024


@pytest.mark.parametrize("filename", ["evil.gif", "evil.svg", "evil.exe", "noextension"])
def test_declared_rejects_unsupported_extension(filename):
    with pytest.raises(AppError) as exc:
        fv.validate_declared(filename=filename, content_type="image/jpeg", size=10)
    assert exc.value.status_code == 422


def test_declared_rejects_unsupported_content_type():
    with pytest.raises(AppError) as exc:
        fv.validate_declared(filename="photo.jpg", content_type="image/gif", size=10)
    assert exc.value.status_code == 422


def test_declared_rejects_extension_and_type_mismatch():
    with pytest.raises(AppError) as exc:
        fv.validate_declared(filename="photo.jpg", content_type="application/pdf", size=10)
    assert exc.value.code == "content_type_mismatch"


def test_declared_rejects_missing_content_type():
    with pytest.raises(AppError):
        fv.validate_declared(filename="photo.jpg", content_type=None, size=10)


def test_declared_rejects_empty_file():
    with pytest.raises(AppError) as exc:
        fv.validate_declared(filename="photo.jpg", content_type="image/jpeg", size=0)
    assert exc.value.code == "empty_file"


def test_declared_rejects_file_over_5_mib():
    with pytest.raises(AppError) as exc:
        fv.validate_declared(
            filename="photo.jpg", content_type="image/jpeg", size=fv.MAX_BYTES + 1
        )
    assert exc.value.code == "file_too_large"


def test_declared_accepts_exactly_5_mib():
    result = fv.validate_declared(
        filename="photo.jpg", content_type="image/jpeg", size=fv.MAX_BYTES
    )
    assert result.size == fv.MAX_BYTES


# ---------------------------------------------------------------------------
# validate_content — real-bytes checks (complete stage)
# ---------------------------------------------------------------------------


def test_content_accepts_a_valid_jpeg():
    result = fv.validate_content(_jpeg(), expected=fv.JPEG)
    assert result.kind is fv.JPEG


def test_content_accepts_a_valid_png():
    result = fv.validate_content(_png(), expected=fv.PNG)
    assert result.kind is fv.PNG


def test_content_accepts_a_valid_pdf():
    result = fv.validate_content(_pdf(b"some body"), expected=fv.PDF)
    assert result.kind is fv.PDF


def test_content_rejects_an_empty_file():
    with pytest.raises(AppError) as exc:
        fv.validate_content(b"", expected=fv.JPEG)
    assert exc.value.code == "empty_file"


def test_content_rejects_a_file_over_5_mib():
    data = _pdf_of_exact_size(fv.MAX_BYTES + 1)
    with pytest.raises(AppError) as exc:
        fv.validate_content(data, expected=fv.PDF)
    assert exc.value.code == "file_too_large"


def test_content_accepts_a_pdf_of_exactly_5_mib():
    data = _pdf_of_exact_size(fv.MAX_BYTES)
    assert len(data) == fv.MAX_BYTES
    result = fv.validate_content(data, expected=fv.PDF)
    assert result.size == fv.MAX_BYTES


def test_content_rejects_a_pdf_renamed_to_jpg():
    # The row says jpg (the client claimed image/jpeg), but the bytes are a PDF.
    with pytest.raises(AppError) as exc:
        fv.validate_content(_pdf(b"x"), expected=fv.JPEG)
    assert exc.value.code == "content_type_mismatch"


def test_content_rejects_a_png_declared_as_jpeg():
    with pytest.raises(AppError) as exc:
        fv.validate_content(_png(), expected=fv.JPEG)
    assert exc.value.code == "content_type_mismatch"


def test_content_rejects_a_damaged_image():
    truncated = _jpeg()[:40]  # valid JPEG magic, body cut off
    with pytest.raises(AppError) as exc:
        fv.validate_content(truncated, expected=fv.JPEG)
    assert exc.value.code in {"corrupt_image", "content_type_mismatch"}


def test_content_rejects_unrecognised_bytes():
    with pytest.raises(AppError) as exc:
        fv.validate_content(b"not an image at all", expected=fv.JPEG)
    assert exc.value.status_code == 422


def test_content_rejects_a_pdf_without_a_trailer():
    with pytest.raises(AppError) as exc:
        fv.validate_content(b"%PDF-1.4\nno end marker here", expected=fv.PDF)
    assert exc.value.code == "corrupt_pdf"


def test_content_rejects_an_image_over_the_pixel_cap(monkeypatch):
    # Keep the test light: lower the cap instead of building a 40 MP image.
    monkeypatch.setattr(fv, "MAX_PIXELS", 100)
    data = _image_bytes("PNG", size=(50, 50))  # 2500 pixels > 100
    with pytest.raises(AppError) as exc:
        fv.validate_content(data, expected=fv.PNG)
    assert exc.value.code == "image_too_large"


# ---------------------------------------------------------------------------
# publishable_image — what is stored, and may be read by anyone
# ---------------------------------------------------------------------------


def _photo(fmt="JPEG", size=(60, 40), **options) -> bytes:
    """A photo as a phone writes it: where it was taken, and that it must be turned."""
    exif = Image.Exif()
    exif[0x0112] = 6  # turn 90 degrees clockwise to show it
    exif.get_ifd(0x8825).update({1: "N", 2: (13.0, 0.0, 23.0), 3: "E", 4: (80.0, 15.0, 0.0)})
    buffer = BytesIO()
    Image.new("RGB", size, "red").save(buffer, format=fmt, exif=exif, **options)
    return buffer.getvalue()


@pytest.mark.parametrize("kind, fmt", [(fv.JPEG, "JPEG"), (fv.PNG, "PNG")])
def test_a_published_image_says_nothing_about_where_it_was_taken(kind, fmt):
    data = _photo(fmt)
    assert dict(Image.open(BytesIO(data)).getexif().get_ifd(0x8825))  # the photo does

    image = Image.open(BytesIO(fv.publishable_image(data, kind)))

    image.load()
    assert (image.format, dict(image.getexif())) == (fmt, {})
    assert image.size == (40, 60)  # turned, because the note that said so is gone


def test_a_published_image_has_no_comment_and_nothing_after_its_end():
    data = _photo(comment=b"my home address") + b"<html><script>"
    published = fv.publishable_image(data, fv.JPEG)
    assert b"home address" not in published and b"<script>" not in published


def test_a_published_png_has_no_text_and_stays_transparent():
    from PIL.PngImagePlugin import PngInfo

    text, buffer = PngInfo(), BytesIO()
    text.add_text("Author", "my full name")
    Image.new("RGBA", (10, 10), (255, 0, 0, 0)).save(buffer, format="PNG", pnginfo=text)

    published = fv.publishable_image(buffer.getvalue(), fv.PNG)

    assert b"full name" not in published
    assert Image.open(BytesIO(published)).getpixel((0, 0))[3] == 0


def test_a_palette_png_stays_transparent():
    source, buffer = Image.new("P", (10, 10), 0), BytesIO()
    source.putpalette([255, 0, 0, 0, 0, 255])
    source.save(buffer, format="PNG", transparency=0)
    published = Image.open(BytesIO(fv.publishable_image(buffer.getvalue(), fv.PNG)))
    assert published.convert("RGBA").getpixel((0, 0))[3] == 0


@pytest.mark.parametrize("size, expected", [((4800, 1200), (2400, 600)), ((300, 200), (300, 200))])
def test_a_published_image_is_shrunk_to_a_sensible_size_and_never_enlarged(size, expected):
    published = fv.publishable_image(_image_bytes("PNG", size), fv.PNG)
    assert Image.open(BytesIO(published)).size == expected


def test_a_published_image_fits_the_size_limit(monkeypatch):
    data = BytesIO()
    Image.effect_noise((400, 400), 100).save(data, format="PNG")
    monkeypatch.setattr(fv, "MAX_BYTES", 60_000)
    assert 0 < len(fv.publishable_image(data.getvalue(), fv.PNG)) <= 60_000


def test_a_phone_jpeg_with_a_second_picture_inside_is_accepted_and_only_the_first_is_kept():
    buffer, picture = BytesIO(), Image.new("RGB", (30, 20), "red")
    picture.save(buffer, format="MPO", save_all=True, append_images=[picture])
    assert fv.validate_content(buffer.getvalue(), expected=fv.JPEG).kind is fv.JPEG
    published = Image.open(BytesIO(fv.publishable_image(buffer.getvalue(), fv.JPEG)))
    assert (published.format, published.size) == ("JPEG", (30, 20))


def test_a_print_jpeg_becomes_one_a_browser_shows():
    published = fv.publishable_image(_image_bytes("JPEG", mode="CMYK"), fv.JPEG)
    assert Image.open(BytesIO(published)).mode == "RGB"
