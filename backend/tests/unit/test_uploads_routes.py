"""Unit tests for the uploads API: route access control with a fake service, and
service logic with a stubbed repository and a fake storage (no DB, no AWS)."""

import uuid
from dataclasses import dataclass, field, replace
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.api.access import current_principal
from app.api.services import get_uploads
from app.core.config import Environment, Settings
from app.core.errors import AppError
from app.core.permissions import Role
from app.main import create_app
from app.modules.identity.principal import Principal
from app.modules.uploads.repository import UploadRow
from app.modules.uploads.schemas import PresignResponse, UploadList, UploadSummary
from app.modules.uploads.service import UploadService
from app.modules.uploads.storage import PresignedUpload, Storage

# ---------------------------------------------------------------------------
# Route access control: fake service, real access rule
# ---------------------------------------------------------------------------


def _principal(role: Role = Role.CUSTOMER) -> Principal:
    return Principal(user_id=uuid.uuid4(), role=role, tenant_id=uuid.uuid4())


@dataclass
class FakeUploadService:
    presigned: PresignResponse | None = None
    summary: UploadSummary | None = None
    listing: UploadList = field(default_factory=lambda: UploadList(items=[]))
    url: str = "https://signed/url"
    raise_: Exception | None = None

    def presign(self, principal, *, filename, content_type, size) -> PresignResponse:
        if self.raise_:
            raise self.raise_
        return self.presigned

    def complete(self, principal, upload_id) -> UploadSummary:
        if self.raise_:
            raise self.raise_
        return self.summary

    def list_uploads(self, principal) -> UploadList:
        return self.listing

    def download_url(self, principal, upload_id, *, as_attachment) -> str:
        if self.raise_:
            raise self.raise_
        return self.url

    def public_url(self, upload_id) -> str:
        if self.raise_:
            raise self.raise_
        return self.url


def _app(fake: FakeUploadService, principal: Principal | None) -> FastAPI:
    app = create_app(Settings(environment=Environment.TEST))
    app.dependency_overrides[get_uploads] = lambda: fake
    if principal is not None:
        app.dependency_overrides[current_principal] = lambda: principal
    return app


def _client(fake, principal) -> TestClient:
    return TestClient(_app(fake, principal))


def test_a_super_admin_is_refused_on_the_shared_upload_route():
    client = _client(FakeUploadService(), _principal(Role.SUPER_ADMIN))
    body = {"filename": "a.png", "content_type": "image/png", "size": 10}
    assert client.post("/api/v1/uploads/presign", json=body).status_code == 403


def test_presign_requires_a_session():
    response = _client(FakeUploadService(), None).post(
        "/api/v1/uploads/presign",
        json={"filename": "a.png", "content_type": "image/png", "size": 10},
    )
    assert response.status_code == 401


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST])
def test_presign_succeeds_for_every_uploader_role(role):
    fake = FakeUploadService(
        presigned=PresignResponse(
            upload_id="id1", url="https://s3/post", fields={"key": "tmp/x"}, key="tmp/x"
        )
    )
    response = _client(fake, _principal(role)).post(
        "/api/v1/uploads/presign",
        json={"filename": "a.png", "content_type": "image/png", "size": 10},
    )
    assert response.status_code == 201
    assert response.json()["url"] == "https://s3/post"


def test_complete_passes_through_a_404():
    fake = FakeUploadService(raise_=AppError(404))
    response = _client(fake, _principal()).post(f"/api/v1/uploads/{uuid.uuid4()}/complete")
    assert response.status_code == 404


def test_list_returns_the_callers_files():
    fake = FakeUploadService(
        listing=UploadList(
            items=[
                UploadSummary(
                    id="1", original_name="a.png", content_type="image/png", size=10,
                    created_at="2026-12-25T00:00:00+00:00",
                    public_url="https://bucket.test/SCPRO/u/images/1.png",
                )
            ]
        )
    )
    response = _client(fake, _principal()).get("/api/v1/uploads")
    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": "1", "original_name": "a.png", "content_type": "image/png",
                "size": 10, "created_at": "2026-12-25T00:00:00+00:00",
                "public_url": "https://bucket.test/SCPRO/u/images/1.png",
            }
        ]
    }


def test_view_and_download_return_a_url():
    fake = FakeUploadService(url="https://signed/get")
    client = _client(fake, _principal())
    uid = uuid.uuid4()
    assert client.get(f"/api/v1/uploads/{uid}").json() == {"url": "https://signed/get"}
    assert client.get(f"/api/v1/uploads/{uid}/download").json() == {"url": "https://signed/get"}


def test_download_passes_through_a_404():
    fake = FakeUploadService(raise_=AppError(404))
    response = _client(fake, _principal()).get(f"/api/v1/uploads/{uuid.uuid4()}/download")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Service logic: fake database + fake storage + stubbed repository
# ---------------------------------------------------------------------------


class _FakeDatabase:
    def run(self, work, role=None, scope=None):
        return work(MagicMock())


@dataclass
class _FakeStorage:
    data: bytes = b""
    puts: list = field(default_factory=list)
    written: bytes = b""
    deletes: list = field(default_factory=list)

    def presign_upload(self, *, key, content_type) -> PresignedUpload:
        return PresignedUpload(url="https://s3/post", fields={"key": key}, key=key)

    def presign_download(self, *, key, filename, as_attachment=True) -> str:
        return f"get:{key}:{'att' if as_attachment else 'inline'}"

    def public_url(self, key) -> str:
        assert key.startswith("SCPRO/"), "a temporary object must never get a public URL"
        return f"https://bucket.test/{key}"

    def read_bytes(self, key, *, limit):
        return self.data

    def put_bytes(self, key, data, *, content_type):
        self.puts.append((key, len(data), content_type))
        self.written = data

    def delete(self, key):
        self.deletes.append(key)


_PRESIGN_BODY = {"filename": "a.png", "content_type": "image/png", "size": 10}


def test_a_super_admin_without_mfa_cannot_upload():
    client = _client(FakeUploadService(), _principal(Role.SUPER_ADMIN))
    assert client.post("/api/v1/admin/uploads/presign", json=_PRESIGN_BODY).status_code == 403


def test_a_super_admin_presigns_and_completes_on_the_admin_routes():
    fake = FakeUploadService(
        presigned=PresignResponse(upload_id="id1", url="https://s3/post", fields={}, key="tmp/x"),
        summary=UploadSummary(
            id="id1", original_name="a.png", content_type="image/png", size=10,
            created_at="2026-12-26T00:00:00+00:00", public_url="https://s3/a.png",
        ),
    )
    admin = Principal(user_id=uuid.uuid4(), role=Role.SUPER_ADMIN, mfa_verified=True)
    client = _client(fake, admin)
    assert client.post("/api/v1/admin/uploads/presign", json=_PRESIGN_BODY).status_code == 201
    assert client.post(f"/api/v1/admin/uploads/{uuid.uuid4()}/complete").status_code == 200


@pytest.mark.parametrize(
    ("principal", "status"),
    [
        (None, 401),
        (_principal(Role.CUSTOMER), 403),
        (_principal(Role.TENANT_ADMIN), 403),
        (_principal(Role.STYLIST), 403),
    ],
)
def test_only_a_super_admin_uses_the_admin_upload_routes(principal, status):
    client = _client(FakeUploadService(), principal)
    presign = client.post("/api/v1/admin/uploads/presign", json=_PRESIGN_BODY)
    complete = client.post(f"/api/v1/admin/uploads/{uuid.uuid4()}/complete")
    assert (presign.status_code, complete.status_code) == (status, status)


@pytest.mark.parametrize(
    "path", ["/api/v1/uploads", "/api/v1/uploads/{id}", "/api/v1/uploads/{id}/download"]
)
def test_a_super_admin_uploads_but_gets_no_file_browsing(path):
    client = _client(FakeUploadService(), _principal(Role.SUPER_ADMIN))
    assert client.get(path.format(id=uuid.uuid4())).status_code == 403


def test_a_super_admin_completes_only_their_own_upload():
    who = _principal(Role.SUPER_ADMIN)
    uid = uuid.uuid4()
    with patch("app.modules.uploads.repository.find", return_value=None) as find:
        with pytest.raises(AppError) as exc:
            _service(_FakeStorage()).complete(who, uid)
    assert exc.value.status_code == 404
    assert find.call_args.kwargs["owner_id"] == who.user_id


def _png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (8, 8)).save(buf, format="PNG")
    return buf.getvalue()


def _pdf() -> bytes:
    return b"%PDF-1.4\nbody\n%%EOF"


def _service(storage: _FakeStorage) -> UploadService:
    return UploadService(_FakeDatabase(), storage, _FakeDatabase())


def _pending(user_id, upload_id, content_type="image/png") -> UploadRow:
    from datetime import UTC, datetime

    return UploadRow(
        id=upload_id,
        original_name="a.png",
        content_type=content_type,
        s3_key=f"tmp/{user_id}/{upload_id}",
        size=10,
        status="pending",
        created_at=datetime(2026, 12, 25, tzinfo=UTC),
    )


def test_presign_records_a_pending_row_and_returns_a_post():
    who = _principal()
    storage = _FakeStorage()
    with patch("app.modules.uploads.repository.insert_pending") as insert:
        result = _service(storage).presign(
            who, filename="a.png", content_type="image/png", size=1000
        )
    insert.assert_called_once()
    kwargs = insert.call_args.kwargs
    assert kwargs["user_id"] == who.user_id
    assert kwargs["content_type"] == "image/png"
    assert kwargs["s3_key"].startswith(f"tmp/{who.user_id}/")
    assert result.key == kwargs["s3_key"]
    assert result.url == "https://s3/post"


def test_presign_rejects_a_bad_type_before_touching_the_database():
    storage = _FakeStorage()
    with patch("app.modules.uploads.repository.insert_pending") as insert:
        with pytest.raises(AppError) as exc:
            _service(storage).presign(
                _principal(), filename="a.gif", content_type="image/gif", size=10
            )
    assert exc.value.status_code == 422
    insert.assert_not_called()


def test_complete_promotes_a_valid_file():
    who = _principal()
    uid = uuid.uuid4()
    storage = _FakeStorage(data=_png())
    with (
        patch("app.modules.uploads.repository.find", return_value=_pending(who.user_id, uid)),
        patch("app.modules.uploads.repository.mark_ready") as mark_ready,
        patch("app.modules.uploads.repository.mark_rejected") as mark_rejected,
    ):
        summary = _service(storage).complete(who, uid)
    assert summary.content_type == "image/png"
    assert storage.puts and storage.puts[0][0] == f"SCPRO/{who.user_id}/images/{uid}.png"
    assert storage.deletes == [f"tmp/{who.user_id}/{uid}"]
    mark_ready.assert_called_once()
    mark_rejected.assert_not_called()


@pytest.mark.parametrize("content_type", ["image/png", "application/pdf"])
def test_complete_stores_an_image_without_hidden_details_and_a_pdf_as_sent(content_type):
    who, uid = _principal(), uuid.uuid4()
    is_image = content_type == "image/png"
    sent = _png() + b"<script>" if is_image else _pdf()
    storage = _FakeStorage(data=sent)
    with (
        patch(
            "app.modules.uploads.repository.find",
            return_value=_pending(who.user_id, uid, content_type),
        ),
        patch("app.modules.uploads.repository.mark_ready") as mark_ready,
    ):
        summary = _service(storage).complete(who, uid)
    assert (b"<script>" in storage.written, storage.written == sent) == (False, not is_image)
    assert summary.size == mark_ready.call_args.kwargs["size"] == len(storage.written)


def test_complete_rejects_a_file_whose_bytes_disagree():
    who = _principal()
    uid = uuid.uuid4()
    storage = _FakeStorage(data=_pdf())  # row says image/png, bytes are a PDF
    with (
        patch("app.modules.uploads.repository.find", return_value=_pending(who.user_id, uid)),
        patch("app.modules.uploads.repository.mark_ready") as mark_ready,
        patch("app.modules.uploads.repository.mark_rejected") as mark_rejected,
    ):
        with pytest.raises(AppError) as exc:
            _service(storage).complete(who, uid)
    assert exc.value.status_code == 422
    assert storage.deletes == [f"tmp/{who.user_id}/{uid}"]
    assert storage.puts == []
    mark_rejected.assert_called_once()
    mark_ready.assert_not_called()


def test_complete_is_404_when_no_pending_row():
    storage = _FakeStorage()
    with patch("app.modules.uploads.repository.find", return_value=None):
        with pytest.raises(AppError) as exc:
            _service(storage).complete(_principal(), uuid.uuid4())
    assert exc.value.status_code == 404


def test_download_url_is_404_when_not_ready():
    storage = _FakeStorage()
    with patch("app.modules.uploads.repository.find", return_value=None):
        with pytest.raises(AppError) as exc:
            _service(storage).download_url(_principal(), uuid.uuid4(), as_attachment=True)
    assert exc.value.status_code == 404


def _ready(upload_id, content_type="image/png", ext="png") -> UploadRow:
    from datetime import UTC, datetime

    return UploadRow(
        id=upload_id,
        original_name=f"banner.{ext}",
        content_type=content_type,
        s3_key=f"SCPRO/u/images/{upload_id}.{ext}",
        size=10,
        status="ready",
        created_at=datetime(2026, 12, 25, tzinfo=UTC),
    )


def test_public_image_url_returns_the_permanent_url_for_a_ready_image():
    uid = uuid.uuid4()
    storage = _FakeStorage()
    with patch("app.modules.uploads.repository.find", return_value=_ready(uid)):
        url = _service(storage).public_image_url(uid)
    assert url == f"https://bucket.test/SCPRO/u/images/{uid}.png"


def test_public_image_url_is_none_for_a_ready_but_non_image_file():
    uid = uuid.uuid4()
    with patch(
        "app.modules.uploads.repository.find",
        return_value=_ready(uid, content_type="application/pdf", ext="pdf"),
    ):
        assert _service(_FakeStorage()).public_image_url(uid) is None


def test_public_image_url_is_none_when_no_ready_row_and_for_a_null_id():
    with patch("app.modules.uploads.repository.find", return_value=None):
        assert _service(_FakeStorage()).public_image_url(uuid.uuid4()) is None
    assert _service(_FakeStorage()).public_image_url(None) is None


def test_public_image_urls_reads_once_and_leaves_out_what_is_not_an_image():
    image, pdf, misplaced, unknown = (uuid.uuid4() for _ in range(4))
    rows = [
        _ready(image),
        _ready(pdf, content_type="application/pdf", ext="pdf"),
        replace(_ready(misplaced), s3_key=f"tmp/u/{misplaced}"),
    ]
    storage = Storage("bucket", client=None, region="r")
    asked = {image, pdf, misplaced, unknown}
    with patch("app.modules.uploads.repository.find_ready", return_value=rows) as find_ready:
        urls = _service(storage).public_image_urls(asked)
    assert urls == {image: f"https://bucket.s3.r.amazonaws.com/SCPRO/u/images/{image}.png"}
    [call] = find_ready.call_args_list
    assert call.args[1] == asked


# ---------------------------------------------------------------------------
# Public URLs. Finished files are anonymously readable by Product Owner decision
# (docs/uploads/PUBLIC_FILES.md); these tests pin what that does and does not open up.
# ---------------------------------------------------------------------------


def test_the_public_url_route_needs_no_session():
    fake = FakeUploadService(url="https://bucket.test/SCPRO/u/images/x.png")
    client = _client(fake, None)  # nobody signed in
    response = client.get(f"/api/v1/public/uploads/{uuid.uuid4()}")
    assert response.status_code == 200
    assert response.json() == {"url": "https://bucket.test/SCPRO/u/images/x.png"}


def test_the_public_url_route_is_404_for_a_file_that_is_not_ready():
    fake = FakeUploadService(raise_=AppError(404))
    response = _client(fake, None).get(f"/api/v1/public/uploads/{uuid.uuid4()}")
    assert response.status_code == 404


def test_there_is_no_public_listing_route():
    """Anyone may read a file whose URL they hold; nobody may enumerate files."""
    response = _client(FakeUploadService(), None).get("/api/v1/public/uploads")
    assert response.status_code == 404


def test_the_signed_in_list_is_still_refused_without_a_session():
    """Public read of objects must not have loosened the API's own access rules."""
    assert _client(FakeUploadService(), None).get("/api/v1/uploads").status_code == 401
