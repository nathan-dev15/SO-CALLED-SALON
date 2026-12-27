"""The Super Admin's audit log pages and their total, run as `salon_platform`."""

from uuid import uuid4

from app.db.roles import DbRole
from app.modules.admin import repository


def test_the_audit_count_matches_what_the_filters_page_through(admin, data):
    data.tenant()
    with admin.transaction(DbRole.PLATFORM) as session:
        total = repository.audit_count(session)
        assert total == len(repository.audit_events(session, limit=total + 1, offset=0))
        assert repository.audit_count(session, actor=uuid4().hex) == 0
        assert repository.audit_count(session, action="tenant.", salon_id=uuid4()) == 0
