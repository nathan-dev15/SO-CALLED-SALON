"""The public home-config read, run as salon_public against real grants and RLS."""

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.core.permissions import Role
from app.db.roles import DbRole
from app.db.session import Scope
from app.modules.admin.repository import daily_report, is_platform_image
from app.modules.home import repository
from app.modules.identity.principal import Principal
from app.modules.uploads import repository as uploads
from app.modules.uploads.service import UploadService
from app.modules.uploads.storage import PresignedUpload


def test_public_role_reads_the_home_config(api):
    with api.transaction(DbRole.PUBLIC) as session:
        row = repository.home_settings(session)
    assert row.home_snow_enabled is True
    assert row.home_hero_style == "light"


def test_public_role_cannot_read_other_settings(api):
    with pytest.raises(ProgrammingError):
        with api.transaction(DbRole.PUBLIC) as session:
            session.execute(text("SELECT hold_minutes FROM platform.settings"))


def test_super_admin_daily_report_runs(admin):
    with admin.transaction(DbRole.PLATFORM) as session:
        rows = daily_report(session, from_day=date(2026, 1, 1), to_day=date(2026, 1, 3))
    assert [row.period for row in rows] == [date(2026, 1, 3), date(2026, 1, 2), date(2026, 1, 1)]


def _upload(su, user_id, *, content_type="image/png", status="ready"):
    upload_id = uuid4()
    su.execute(
        "INSERT INTO files.uploads (id, user_id, original_name, content_type, s3_key, size, status)"
        " VALUES (%s, %s, 'banner', %s, %s, 10, %s)",
        (upload_id, user_id, content_type, f"SCPRO/{upload_id.hex}", status),
    )
    return upload_id


@pytest.mark.parametrize(
    ("by_super_admin", "content_type", "status", "accepted"),
    [
        (True, "image/png", "ready", True),
        (True, "image/jpeg", "ready", True),
        (False, "image/png", "ready", False),  # a customer's or salon's picture
        (True, "application/pdf", "ready", False),
        (True, "image/png", "pending", False),
        (True, "image/png", "rejected", False),
    ],
)
def test_only_a_super_admins_ready_image_can_be_the_banner(
    admin, su, data, by_super_admin, content_type, status, accepted
):
    user_id = data.user()
    if by_super_admin:
        su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (user_id,))
    upload_id = _upload(su, user_id, content_type=content_type, status=status)
    with admin.transaction(DbRole.PLATFORM) as session:
        assert is_platform_image(session, upload_id) is accepted


def test_an_unknown_upload_cannot_be_the_banner(admin):
    with admin.transaction(DbRole.PLATFORM) as session:
        assert is_platform_image(session, uuid4()) is False


def _super_admin(su, data):
    user_id = data.user()
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (user_id,))
    return user_id


def _insert(admin, *, acting, owner):
    upload_id = uuid4()

    def work(session):
        uploads.insert_pending(
            session,
            upload_id=upload_id,
            user_id=owner,
            original_name="banner.png",
            content_type="image/png",
            s3_key=f"tmp/{upload_id.hex}",
            size=10,
        )

    admin.run(work, DbRole.PLATFORM, Scope(user_id=acting))
    return upload_id


def test_a_super_admin_uploads_an_image_that_can_be_the_banner(admin, su, data):
    me = _super_admin(su, data)
    upload_id = _insert(admin, acting=me, owner=me)
    admin.run(
        lambda s: uploads.mark_ready(s, upload_id=upload_id, s3_key="SCPRO/b.png", size=10),
        DbRole.PLATFORM,
        Scope(user_id=me),
    )
    with admin.transaction(DbRole.PLATFORM) as session:
        assert is_platform_image(session, upload_id) is True


def test_the_platform_role_cannot_write_an_upload_for_someone_else(admin, su, data):
    me = _super_admin(su, data)
    with pytest.raises(ProgrammingError):
        _insert(admin, acting=me, owner=data.user())


def test_the_platform_role_cannot_find_or_finish_someone_elses_upload(admin, su, data):
    me, other = _super_admin(su, data), data.user()
    theirs = _upload(su, other, status="pending")

    def work(session):
        assert (
            uploads.find(session, upload_id=theirs, status="pending", owner_id=me) is None
        )
        uploads.mark_ready(session, upload_id=theirs, s3_key="SCPRO/taken.png", size=10)

    admin.run(work, DbRole.PLATFORM, Scope(user_id=me))
    row = su.execute("SELECT status FROM files.uploads WHERE id = %s", (theirs,)).fetchone()
    assert "pending" in str(row)


class _Presigner:
    """Stands in for storage: presign is the only step that needs both databases to be right."""

    def presign_upload(self, *, key, content_type):
        return PresignedUpload(url="https://files.example.test", fields={}, key=key)


def test_the_upload_service_uses_the_admin_database_for_a_super_admin(api, admin, su, data):
    me = _super_admin(su, data)
    principal = Principal(user_id=me, role=Role.SUPER_ADMIN, mfa_verified=True)
    service = UploadService(api, _Presigner(), admin)
    made = service.presign(principal, filename="b.png", content_type="image/png", size=10)
    row = su.execute("SELECT user_id FROM files.uploads WHERE id = %s", (made.upload_id,))
    assert str(me) in str(row.fetchone())
