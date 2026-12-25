"""The public home-config read, run as salon_public against real grants and RLS."""

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db.roles import DbRole
from app.modules.admin.repository import daily_report, is_platform_image
from app.modules.home import repository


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
