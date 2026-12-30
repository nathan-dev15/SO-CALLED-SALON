"""The upload use cases: request a presigned upload, complete it after a content
check, list the caller's files, and hand out short-lived download URLs.

Owner and role come from the session, never the request. The three uploader
roles (customer, tenant admin, stylist) each own their rows by app.user_id, so
row security does the owner check; the service adds the status rules and 404s.
"""

import logging
from collections.abc import Collection
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.file_validation import (
    kind_for_content_type,
    publishable_image,
    validate_content,
    validate_declared,
)
from app.core.permissions import Role
from app.db.models.uploads import UploadStatus
from app.db.roles import DbRole
from app.db.session import Database, Scope
from app.modules.identity.principal import Principal
from app.modules.uploads import repository as repo
from app.modules.uploads import storage as keys
from app.modules.uploads.repository import UploadRow
from app.modules.uploads.schemas import PresignResponse, UploadList, UploadSummary
from app.modules.uploads.storage import MAX_UPLOAD_BYTES, Storage

logger = logging.getLogger("app.uploads")

# Only these roles reach the service: the route's access rule refuses the rest.
_DB_ROLE = {
    Role.CUSTOMER: DbRole.CUSTOMER,
    Role.TENANT_ADMIN: DbRole.TENANT,
    Role.STYLIST: DbRole.STYLIST,
    Role.SUPER_ADMIN: DbRole.PLATFORM,
}
_LIST_LIMIT = 100


def _summary(row: UploadRow, storage: Storage) -> UploadSummary:
    return UploadSummary(
        id=str(row.id),
        original_name=row.original_name,
        content_type=row.content_type,
        size=row.size,
        created_at=row.created_at.isoformat(),
        public_url=storage.public_url(row.s3_key),
    )


def is_image(row: UploadRow) -> bool:
    kind = kind_for_content_type(row.content_type)
    return kind is not None and kind.is_image


class UploadService:
    def __init__(
        self, database: Database, storage: Storage, admin: Database | None = None
    ) -> None:
        self._database = database
        self._admin = admin
        self._storage = storage

    def _run(self, principal: Principal, work):
        # Only the admin database may take the platform role.
        database = self._admin if principal.role is Role.SUPER_ADMIN else self._database
        if database is None:
            raise AppError(503)
        return database.run(work, _DB_ROLE[principal.role], Scope(user_id=principal.user_id))

    def presign(
        self, principal: Principal, *, filename: str, content_type: str, size: int
    ) -> PresignResponse:
        """Check the declared metadata, record a pending row, return a presigned POST."""
        declared = validate_declared(filename=filename, content_type=content_type, size=size)
        upload_id = uuid4()
        key = keys.temp_key(principal.user_id, upload_id)

        def work(session: Session) -> None:
            repo.insert_pending(
                session,
                upload_id=upload_id,
                user_id=principal.user_id,
                original_name=filename,
                content_type=declared.content_type,
                s3_key=key,
                size=size,
            )

        self._run(principal, work)
        presigned = self._storage.presign_upload(key=key, content_type=declared.content_type)
        return PresignResponse(
            upload_id=str(upload_id),
            url=presigned.url,
            fields=presigned.fields,
            key=presigned.key,
        )

    def complete(self, principal: Principal, upload_id) -> UploadSummary:
        """Validate the uploaded bytes and promote the file, or reject it.

        Reads the temporary object, decodes/checks it, and on success writes it to
        the final key, deletes the temporary one and marks the row ready. A PDF is
        written as it was sent, an image without its hidden details such as GPS.
        An invalid file is deleted and the row marked rejected.
        A missing or already-handled upload is a 404.
        """
        # The platform role can read every row, so ownership is filtered here as well as by RLS.
        pending = self._run(
            principal,
            lambda s: repo.find(
                s, upload_id=upload_id, status=UploadStatus.PENDING, owner_id=principal.user_id
            ),
        )
        if pending is None:
            raise AppError(404)

        expected = kind_for_content_type(pending.content_type)
        assert expected is not None, "a stored content_type is always one of the allowed kinds"

        try:
            data = self._storage.read_bytes(pending.s3_key, limit=MAX_UPLOAD_BYTES)
            validate_content(data, expected=expected)
            if expected.is_image:
                data = publishable_image(data, expected)
        except (AppError, ValueError) as problem:
            self._safe_delete(pending.s3_key)
            self._run(principal, lambda s: repo.mark_rejected(s, upload_id=upload_id))
            if isinstance(problem, AppError):
                raise
            raise AppError(
                422, code="file_too_large", message="The file is larger than 5 MiB."
            ) from problem

        final = keys.final_key(principal.user_id, upload_id, expected.ext)
        self._storage.put_bytes(final, data, content_type=pending.content_type)
        self._safe_delete(pending.s3_key)
        self._run(
            principal,
            lambda s: repo.mark_ready(s, upload_id=upload_id, s3_key=final, size=len(data)),
        )
        return _summary(
            UploadRow(
                id=pending.id,
                original_name=pending.original_name,
                content_type=pending.content_type,
                s3_key=final,
                size=len(data),
                status=UploadStatus.READY,
                created_at=pending.created_at,
            ),
            self._storage,
        )

    def list_uploads(self, principal: Principal) -> UploadList:
        rows = self._run(principal, lambda s: repo.list_ready(s, limit=_LIST_LIMIT))
        return UploadList(items=[_summary(row, self._storage) for row in rows])

    def public_url(self, upload_id) -> str:
        """The permanent URL of any ready file, for a caller with no session.

        The object is anonymously readable in S3 (docs/uploads/PUBLIC_FILES.md), so
        this endpoint hands out no access that the URL itself does not already give.
        It reads as the public role, whose policy (migration 0021) sees ready rows
        and nothing else, so a pending or rejected id is a 404 and a temporary key
        can never be turned into a URL.
        """
        ready = self._database.run(
            lambda s: repo.find(s, upload_id=upload_id, status=UploadStatus.READY),
            DbRole.PUBLIC,
        )
        if ready is None:
            raise AppError(404)
        return self._storage.public_url(ready.s3_key)

    def public_image_url(self, upload_id) -> str | None:
        """The permanent URL of a ready image upload, or None — never raises.

        For the public home-page config: a missing, unready, non-image or unset banner id must
        leave the banner null, not fail the whole page. Reads as the public role (policy 0021
        sees ready rows only), then confirms the file is an image before exposing its URL, so an
        id pointing at a ready PDF is treated as no banner.
        """
        if upload_id is None:
            return None
        ready = self._database.run(
            lambda s: repo.find(s, upload_id=upload_id, status=UploadStatus.READY),
            DbRole.PUBLIC,
        )
        if ready is None or not is_image(ready):
            return None
        return self._storage.public_url(ready.s3_key)

    def public_image_urls(self, upload_ids: Collection[UUID]) -> dict[UUID, str]:
        """`public_image_url` for many ids in one query. An id without a URL is left out."""
        ready = self._database.run(lambda s: repo.find_ready(s, upload_ids), DbRole.PUBLIC)
        urls: dict[UUID, str] = {}
        for row in ready:
            if is_image(row):
                try:
                    urls[row.id] = self._storage.public_url(row.s3_key)
                except ValueError:  # not a final object, so it has no public URL
                    logger.warning("Ready upload without a public address: %s", row.id)
        return urls

    def download_url(self, principal: Principal, upload_id, *, as_attachment: bool) -> str:
        """A short-lived URL for one of the caller's own ready files, else 404."""
        ready = self._run(
            principal, lambda s: repo.find(s, upload_id=upload_id, status=UploadStatus.READY)
        )
        if ready is None:
            raise AppError(404)
        return self._storage.presign_download(
            key=ready.s3_key, filename=ready.original_name, as_attachment=as_attachment
        )

    def _safe_delete(self, key: str) -> None:
        try:
            self._storage.delete(key)
        except Exception:  # noqa: BLE001 - a failed cleanup must not mask the real outcome
            pass
