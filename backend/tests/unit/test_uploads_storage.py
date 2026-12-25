"""Unit tests for the S3 storage service (app.modules.uploads.storage).

The boto3 client is a stub: these tests pin the presigned-POST policy, the key
layout, the download Content-Disposition, and the read-size guard, without any
network or AWS credentials.
"""

from io import BytesIO
from unittest.mock import MagicMock

import pytest

from app.core.config import Environment, Settings
from app.modules.uploads import storage as st
from app.modules.uploads.storage import Storage


def _storage() -> tuple[Storage, MagicMock]:
    client = MagicMock()
    return Storage("the-bucket", client), client


# ---------------------------------------------------------------------------
# Key layout (the paths in the spec)
# ---------------------------------------------------------------------------


def test_temp_key_is_under_tmp_and_the_user():
    assert st.temp_key("u1", "abc") == "tmp/u1/abc"


def test_final_key_is_under_scpro_images_with_the_extension():
    assert st.final_key("u1", "abc", "jpg") == "SCPRO/u1/images/abc.jpg"


# ---------------------------------------------------------------------------
# presign_upload
# ---------------------------------------------------------------------------


def test_presign_upload_pins_type_and_a_1_to_5_mib_size_range():
    storage, client = _storage()
    client.generate_presigned_post.return_value = {
        "url": "https://s3.example/the-bucket",
        "fields": {"key": "tmp/u1/abc", "Content-Type": "image/png"},
    }

    result = storage.presign_upload(key="tmp/u1/abc", content_type="image/png")

    assert result.key == "tmp/u1/abc"
    kwargs = client.generate_presigned_post.call_args.kwargs
    assert kwargs["Bucket"] == "the-bucket"
    assert kwargs["Key"] == "tmp/u1/abc"
    assert kwargs["Fields"] == {"Content-Type": "image/png"}
    assert {"Content-Type": "image/png"} in kwargs["Conditions"]
    assert ["content-length-range", 1, st.MAX_UPLOAD_BYTES] in kwargs["Conditions"]
    assert kwargs["ExpiresIn"] == st.UPLOAD_URL_TTL_SECONDS == 300


# ---------------------------------------------------------------------------
# presign_download
# ---------------------------------------------------------------------------


def test_presign_download_sets_a_one_hour_attachment_url():
    storage, client = _storage()
    client.generate_presigned_url.return_value = "https://s3.example/get"

    url = storage.presign_download(key="SCPRO/u1/images/abc.jpg", filename="my photo.jpg")

    assert url == "https://s3.example/get"
    args, kwargs = client.generate_presigned_url.call_args
    assert args[0] == "get_object"
    assert kwargs["ExpiresIn"] == st.DOWNLOAD_URL_TTL_SECONDS == 3600
    assert kwargs["Params"]["ResponseContentDisposition"] == (
        'attachment; filename="my photo.jpg"'
    )


def test_presign_download_strips_quotes_and_newlines_from_the_filename():
    storage, client = _storage()
    client.generate_presigned_url.return_value = "u"

    storage.presign_download(key="k", filename='ev"il\r\nname.jpg')

    disposition = client.generate_presigned_url.call_args.kwargs["Params"][
        "ResponseContentDisposition"
    ]
    assert '"' not in disposition.split("filename=", 1)[1][1:-1]
    assert "\n" not in disposition and "\r" not in disposition


# ---------------------------------------------------------------------------
# read_bytes guard
# ---------------------------------------------------------------------------


def test_read_bytes_returns_the_object_body():
    storage, client = _storage()
    client.get_object.return_value = {"Body": BytesIO(b"hello")}
    assert storage.read_bytes("k", limit=10) == b"hello"


def test_read_bytes_refuses_an_object_over_the_limit():
    storage, client = _storage()
    client.get_object.return_value = {"Body": BytesIO(b"x" * 20)}
    with pytest.raises(ValueError):
        storage.read_bytes("k", limit=10)


# ---------------------------------------------------------------------------
# from_settings
# ---------------------------------------------------------------------------


def test_from_settings_returns_none_without_a_bucket():
    settings = Settings(environment=Environment.TEST)
    assert Storage.from_settings(settings) is None


# ---------------------------------------------------------------------------
# Permanent public URLs (docs/uploads/PUBLIC_FILES.md)
# ---------------------------------------------------------------------------


def test_public_url_is_the_plain_aws_url_with_no_signature():
    storage = Storage("scpro-s3-dev", MagicMock(), region="ap-south-1")
    url = storage.public_url("SCPRO/user-1/images/file-1.png")
    assert url == "https://scpro-s3-dev.s3.ap-south-1.amazonaws.com/SCPRO/user-1/images/file-1.png"
    # No credentials, expiry or signature: the link never goes stale, and never expires.
    assert "X-Amz-" not in url and "?" not in url


def test_public_url_refuses_a_temporary_key():
    """tmp/ holds bytes nobody has checked yet; it is not public and must never leak."""
    storage = Storage("scpro-s3-dev", MagicMock(), region="ap-south-1")
    with pytest.raises(ValueError):
        storage.public_url("tmp/user-1/abcdef")


def test_public_url_uses_the_endpoint_when_one_is_configured():
    """A local S3 stand-in is not AWS-shaped, so the configured endpoint wins."""
    settings = Settings(
        environment=Environment.TEST,
        uploads_bucket="scpro-s3-dev",
        uploads_region="ap-south-1",
        uploads_endpoint_url="http://127.0.0.1:4566",
    )
    storage = Storage.from_settings(settings)
    assert storage is not None
    assert storage.public_url("SCPRO/u/images/f.png") == (
        "http://127.0.0.1:4566/scpro-s3-dev/SCPRO/u/images/f.png"
    )
