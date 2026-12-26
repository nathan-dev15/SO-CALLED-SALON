"""The Super Admin's user and stylist lists, run as `salon_platform`."""

from uuid import uuid4

from app.db.roles import DbRole
from app.modules.admin import repository


def test_every_user_filter_and_sort_runs(admin, data):
    data.tenant()
    with admin.transaction(DbRole.PLATFORM) as session:
        total, groups = repository.user_counts(session, repository.ALL_USERS)
        assert total == sum(count for _, _, count in groups)
        for sort in ("recent", "name", "email", "role", "status"):
            for desc in (False, True):
                repository.users(session, limit=5, offset=0, sort=sort, desc=desc)
        nobody = repository.UserFilters(uuid4().hex, "CUSTOMER", "active")
        assert repository.users(session, limit=5, offset=0, filters=nobody) == []


def test_every_stylist_filter_and_sort_runs(admin, data):
    with admin.transaction(DbRole.PLATFORM) as session:
        total, groups = repository.stylist_counts(session, repository.ALL_STYLISTS)
        assert total == sum(count for _, _, count in groups)
        for sort in ("recent", "name", "salon", "branches", "status"):
            for desc in (False, True):
                repository.stylists(session, limit=5, offset=0, sort=sort, desc=desc)
        nobody = repository.StylistFilters(uuid4().hex, "active", "none")
        assert repository.stylists(session, limit=5, offset=0, filters=nobody) == []
