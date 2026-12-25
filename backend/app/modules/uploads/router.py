"""Upload routes for customers, salon partners and the Super Admin's banner.

Every route is owner-scoped: the session account owns its rows, and a file that
is not the caller's own, or not yet ready, is a 404.
"""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.access import allow, public
from app.api.services import get_uploads
from app.core.permissions import Role
from app.modules.identity.principal import Principal
from app.modules.uploads.schemas import (
    DownloadResponse,
    PresignRequest,
    PresignResponse,
    UploadList,
    UploadSummary,
)
from app.modules.uploads.service import UploadService

router = APIRouter(prefix="/api/v1")

_uploader = allow(Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST)
# A Super Admin only sends a file (the home-page banner), on admin routes of its own.
# The banner is a home-page setting, so sending it needs the same permission as saving the settings.
_admin = allow(Role.SUPER_ADMIN, permission="super_admin.settings.write")


@router.post("/uploads/presign", status_code=201)
def presign(
    body: PresignRequest,
    principal: Principal = Depends(_uploader),
    uploads: UploadService = Depends(get_uploads),
) -> PresignResponse:
    return uploads.presign(
        principal, filename=body.filename, content_type=body.content_type, size=body.size
    )


@router.post("/uploads/{upload_id}/complete")
def complete(
    upload_id: UUID,
    principal: Principal = Depends(_uploader),
    uploads: UploadService = Depends(get_uploads),
) -> UploadSummary:
    return uploads.complete(principal, upload_id)


@router.post("/admin/uploads/presign", status_code=201)
def presign_banner(
    body: PresignRequest,
    principal: Principal = Depends(_admin),
    uploads: UploadService = Depends(get_uploads),
) -> PresignResponse:
    return uploads.presign(
        principal, filename=body.filename, content_type=body.content_type, size=body.size
    )


@router.post("/admin/uploads/{upload_id}/complete")
def complete_banner(
    upload_id: UUID,
    principal: Principal = Depends(_admin),
    uploads: UploadService = Depends(get_uploads),
) -> UploadSummary:
    return uploads.complete(principal, upload_id)


@router.get("/uploads")
def list_uploads(
    principal: Principal = Depends(_uploader),
    uploads: UploadService = Depends(get_uploads),
) -> UploadList:
    return uploads.list_uploads(principal)


@router.get("/uploads/{upload_id}")
def view(
    upload_id: UUID,
    principal: Principal = Depends(_uploader),
    uploads: UploadService = Depends(get_uploads),
) -> DownloadResponse:
    return DownloadResponse(
        url=uploads.download_url(principal, upload_id, as_attachment=False)
    )


@router.get("/uploads/{upload_id}/download")
def download(
    upload_id: UUID,
    principal: Principal = Depends(_uploader),
    uploads: UploadService = Depends(get_uploads),
) -> DownloadResponse:
    return DownloadResponse(
        url=uploads.download_url(principal, upload_id, as_attachment=True)
    )


@router.get("/public/uploads/{upload_id}", dependencies=[Depends(public)])
def public_url(
    upload_id: UUID,
    uploads: UploadService = Depends(get_uploads),
) -> DownloadResponse:
    """The permanent URL of a ready file, with no session.

    Finished files are anonymously readable in S3 by a Product Owner decision
    (docs/uploads/PUBLIC_FILES.md), so this route reveals nothing the URL does
    not already give away. It answers only for ready files, never lists, and
    cannot reach a temporary object.
    """
    return DownloadResponse(url=uploads.public_url(upload_id))
