"""One place that decides whether an uploaded file is acceptable.

Used by the whole application. Nothing here touches S3, the database or the
request directly: it takes declared metadata or raw bytes and either returns a
normalised description or raises ``AppError`` (422). The content check never
trusts the file name or the declared ``Content-Type`` — it inspects the bytes.

Phase 1 accepts JPEG, PNG and PDF, at most 5 MiB, never empty. Images are fully
decoded with Pillow and capped at 40 million pixels; PDFs are checked by their
own structure (Pillow cannot decode a PDF).
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import AppError

MAX_BYTES = 5 * 1024 * 1024  # 5 MiB
MAX_PIXELS = 40_000_000  # 40 megapixels, for images only
PUBLISHED_SIDE = 2400  # pixels; the longest side of a stored image


@dataclass(frozen=True)
class FileKind:
    """A supported file type. ``ext`` is the extension the final S3 key uses."""

    ext: str
    content_type: str
    is_image: bool


# The canonical kinds, keyed by their final extension.
JPEG = FileKind(ext="jpg", content_type="image/jpeg", is_image=True)
PNG = FileKind(ext="png", content_type="image/png", is_image=True)
PDF = FileKind(ext="pdf", content_type="application/pdf", is_image=False)

KINDS: dict[str, FileKind] = {JPEG.ext: JPEG, PNG.ext: PNG, PDF.ext: PDF}

# A file-name extension (lower-case, no dot) maps to one canonical kind.
_EXTENSIONS: dict[str, FileKind] = {
    "jpg": JPEG,
    "jpeg": JPEG,
    "png": PNG,
    "pdf": PDF,
}

# A declared Content-Type (type/subtype only) maps to one canonical kind.
_CONTENT_TYPES: dict[str, FileKind] = {
    JPEG.content_type: JPEG,
    PNG.content_type: PNG,
    PDF.content_type: PDF,
}


@dataclass(frozen=True)
class DeclaredFile:
    """What the client claimed, after it has passed the cheap checks."""

    kind: FileKind
    size: int

    @property
    def content_type(self) -> str:
        return self.kind.content_type


@dataclass(frozen=True)
class ValidatedContent:
    """The result of inspecting the real bytes."""

    kind: FileKind
    size: int


def kind_for_content_type(content_type: str) -> FileKind | None:
    """The canonical kind for a stored Content-Type, or None if unsupported."""
    return _CONTENT_TYPES.get(_bare_content_type(content_type))


def _reject(message: str, *, code: str = "unsupported_file") -> AppError:
    return AppError(422, code=code, message=message)


def _extension(filename: str) -> str:
    _, _, ext = filename.rpartition(".")
    return ext.strip().lower() if "." in filename else ""


def _bare_content_type(content_type: str | None) -> str:
    # Drop any parameters, e.g. "image/jpeg; charset=binary" -> "image/jpeg".
    return (content_type or "").split(";", 1)[0].strip().lower()


def validate_declared(*, filename: str, content_type: str | None, size: int) -> DeclaredFile:
    """Check the metadata a client sends before a presigned upload is issued.

    Raises ``AppError`` (422) when the extension or declared type is not
    allowed, when the two disagree, or when the size is empty or over 5 MiB.
    """
    kind_by_ext = _EXTENSIONS.get(_extension(filename))
    if kind_by_ext is None:
        raise _reject("Only JPEG, PNG and PDF files are allowed.")

    kind_by_type = _CONTENT_TYPES.get(_bare_content_type(content_type))
    if kind_by_type is None:
        raise _reject("Only JPEG, PNG and PDF files are allowed.", code="unsupported_content_type")

    if kind_by_ext is not kind_by_type:
        raise _reject(
            "The file extension and its type do not match.", code="content_type_mismatch"
        )

    _check_size(size)
    return DeclaredFile(kind=kind_by_ext, size=size)


def validate_content(data: bytes, *, expected: FileKind) -> ValidatedContent:
    """Check the real bytes of a file against the kind we expect it to be.

    ``expected`` is the kind recorded when the upload was requested. Raises
    ``AppError`` (422) for an empty or oversized file, a type that does not
    match the bytes, a corrupt or undecodable image, or one over 40 MP.
    """
    _check_size(len(data))

    detected = _sniff(data)
    if detected is None:
        raise _reject("The file is not a JPEG, PNG or PDF.", code="unsupported_file")
    if detected is not expected:
        raise _reject(
            "The file contents do not match the declared type.", code="content_type_mismatch"
        )

    if expected.is_image:
        _decode_image(data, expected)
    else:
        _check_pdf(data)

    return ValidatedContent(kind=expected, size=len(data))


def publishable_image(data: bytes, kind: FileKind) -> bytes:
    """The picture alone, written again from the pixels of a checked image.

    A finished file can be read by anyone, and a phone writes into a photo where it was taken.
    So nothing but the pixels and their colour profile is kept: no EXIF, comment or text, and
    nothing that followed the end of the image. It is also shrunk to `PUBLISHED_SIDE`, because
    a small file can still be a picture that is far too large for a phone to show.
    """
    try:
        image = ImageOps.exif_transpose(Image.open(BytesIO(data)))
        profile = image.info.get("icc_profile")
        if image.has_transparency_data:
            image = image.convert("RGBA")
        elif image.mode in ("P", "CMYK", "YCCK"):
            # The profile of a print image describes its inks, not the colours it is turned into.
            profile = None if image.mode != "P" else profile
            image = image.convert("RGB")
        image.info = {}  # Pillow writes some of it, such as a comment, without being asked
        image.thumbnail((PUBLISHED_SIDE, PUBLISHED_SIDE))
        while len(written := _written(image, kind, profile)) > MAX_BYTES:
            image = image.resize((max(1, image.width * 3 // 4), max(1, image.height * 3 // 4)))
        return written
    except (OSError, ValueError) as exc:
        raise _reject("The image could not be read.", code="corrupt_image") from exc


def _written(image: Image.Image, kind: FileKind, profile: bytes | None) -> bytes:
    buffer = BytesIO()
    if kind is JPEG:
        image.save(buffer, format="JPEG", quality=90, icc_profile=profile)
    else:
        image.save(buffer, format="PNG", icc_profile=profile)
    return buffer.getvalue()


def _check_size(size: int) -> None:
    if size <= 0:
        raise _reject("The file is empty.", code="empty_file")
    if size > MAX_BYTES:
        raise _reject("The file is larger than 5 MiB.", code="file_too_large")


def _sniff(data: bytes) -> FileKind | None:
    """Return the kind implied by the leading bytes, or ``None``."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if data.startswith(b"\xff\xd8\xff"):
        return JPEG
    if data.startswith(b"%PDF-"):
        return PDF
    return None


def _decode_image(data: bytes, expected: FileKind) -> None:
    # MPO: a JPEG with further pictures after the first, as many phones write it.
    allowed = {"jpg": ("JPEG", "MPO"), "png": ("PNG",)}[expected.ext]
    try:
        image = Image.open(BytesIO(data))
        # ``size`` comes from the header, so the pixel cap is enforced before a
        # full decode — a decompression bomb is rejected, not expanded.
        width, height = image.size
        if width * height > MAX_PIXELS:
            raise _reject("The image is larger than 40 megapixels.", code="image_too_large")
        if image.format not in allowed:
            raise _reject(
                "The file contents do not match the declared type.", code="content_type_mismatch"
            )
        image.load()  # force a full decode, so a truncated or corrupt image is caught here
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise _reject("The image could not be read.", code="corrupt_image") from exc


def _check_pdf(data: bytes) -> None:
    # Pillow cannot decode PDF; check the structural markers a real PDF carries.
    if not data.startswith(b"%PDF-"):
        raise _reject("The file is not a valid PDF.", code="corrupt_pdf")
    if b"%%EOF" not in data[-1024:]:
        raise _reject("The file is not a valid PDF.", code="corrupt_pdf")
