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
