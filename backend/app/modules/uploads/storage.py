"""The one place that talks to S3 for uploads. No validation, no database.

A browser uploads straight to a temporary key with a presigned POST whose policy
pins the content type and caps the size; the server then reads those bytes once,
and — after the content check elsewhere — writes the same bytes to the final key
and deletes the temporary one.

Two ways out of the bucket, deliberately different:
  * `tmp/*` is private. Nothing may read it but this service.
  * `SCPRO/*` is anonymously readable, by a Product Owner decision of 2026-12-25
    (docs/uploads/PUBLIC_FILES.md). `public_url` builds the permanent link, and
    `presign_download` still issues short-lived signed URLs for the owner's own
    screens. A finished file is world-readable to anyone who learns its URL.

Credentials are never passed in here: boto3 resolves them from the environment
or the instance role. Only the bucket, region and (for a local stand-in) the
endpoint come from settings.
"""

from __future__ import annotations

from dataclasses import dataclass

import boto3
from botocore.config import Config

from app.core.config import Settings

TEMP_PREFIX = "tmp"
FINAL_PREFIX = "SCPRO"
UPLOAD_URL_TTL_SECONDS = 5 * 60
DOWNLOAD_URL_TTL_SECONDS = 60 * 60
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def temp_key(user_id, upload_id) -> str:
    """Where the browser uploads before the content is checked."""
    return f"{TEMP_PREFIX}/{user_id}/{upload_id}"


def final_key(user_id, upload_id, extension: str) -> str:
    """Where the checked bytes are kept."""
    return f"{FINAL_PREFIX}/{user_id}/images/{upload_id}.{extension}"


def _safe_filename(name: str) -> str:
    # The name goes into a Content-Disposition header; keep it to a single safe line.
    cleaned = "".join(c for c in name if c.isprintable() and c not in '"\\\r\n').strip()
    return cleaned[:200] or "download"


@dataclass(frozen=True)
class PresignedUpload:
    """A one-shot presigned POST the browser submits the file to."""

    url: str
    fields: dict[str, str]
    key: str


class Storage:
    """A thin wrapper over an S3 client, scoped to one bucket."""

    def __init__(self, bucket: str, client, *, region: str = "", public_base: str = "") -> None:
        self._bucket = bucket
        self._client = client
        self._region = region
        # Set only for a local S3 stand-in, whose public URLs are not AWS-shaped.
        self._public_base = public_base

    @classmethod
    def from_settings(cls, settings: Settings) -> Storage | None:
        """Return a Storage, or None when no bucket is configured (uploads disabled)."""
        if not settings.uploads_bucket:
            return None
        endpoint = settings.uploads_endpoint_url or None
        client = boto3.client(
            "s3",
            region_name=settings.uploads_region,
            endpoint_url=endpoint,
            config=Config(signature_version="s3v4"),
        )
        return cls(
            settings.uploads_bucket,
            client,
            region=settings.uploads_region or "",
            public_base=f"{endpoint}/{settings.uploads_bucket}" if endpoint else "",
        )

    def presign_upload(self, *, key: str, content_type: str) -> PresignedUpload:
        """A presigned POST pinned to one key, type and a 1..5 MiB size range."""
        result = self._client.generate_presigned_post(
            Bucket=self._bucket,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", 1, MAX_UPLOAD_BYTES],
            ],
            ExpiresIn=UPLOAD_URL_TTL_SECONDS,
        )
        return PresignedUpload(url=result["url"], fields=result["fields"], key=key)

    def presign_download(self, *, key: str, filename: str, as_attachment: bool = True) -> str:
        """A short-lived GET URL for one object under its original file name.

        `as_attachment` forces a download; False lets the browser show it inline.
        """
        disposition = "attachment" if as_attachment else "inline"
        return self._client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "ResponseContentDisposition": (
                    f'{disposition}; filename="{_safe_filename(filename)}"'
                ),
            },
            ExpiresIn=DOWNLOAD_URL_TTL_SECONDS,
        )

    def public_url(self, key: str) -> str:
        """The permanent, unsigned URL of a final object.

        Only meaningful because the bucket policy grants anonymous s3:GetObject on
        `SCPRO/*` — a Product Owner decision taken on 2026-12-25, recorded in
        docs/uploads/PUBLIC_FILES.md. Anyone who learns this URL can read the file,
        for as long as the object exists. `tmp/*` is NOT public, so never build a
        public URL for a temporary key.
        """
        if not key.startswith(f"{FINAL_PREFIX}/"):
            raise ValueError("only final objects are public")
        base = self._public_base or f"https://{self._bucket}.s3.{self._region}.amazonaws.com"
        return f"{base}/{key}"

    def read_bytes(self, key: str, *, limit: int = MAX_UPLOAD_BYTES) -> bytes:
        """Read an object, refusing anything larger than `limit` bytes."""
        body = self._client.get_object(Bucket=self._bucket, Key=key)["Body"]
        try:
            data = body.read(limit + 1)
        finally:
            body.close()
        if len(data) > limit:
            raise ValueError("object is larger than the allowed size")
        return data

    def put_bytes(self, key: str, data: bytes, *, content_type: str) -> None:
        """Write the checked bytes to the final, private key."""
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)
