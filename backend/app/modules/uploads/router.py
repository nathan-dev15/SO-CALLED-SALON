"""Upload routes for customers and salon partners (design P9 phase 1).

Every route is owner-scoped: the session account owns its rows, and a file that
is not the caller's own, or not yet ready, is a 404.
"""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.access import allow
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
