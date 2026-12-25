"""The public home-config read, run as salon_public against real grants and RLS."""

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db.roles import DbRole
from app.modules.admin.repository import daily_report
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
