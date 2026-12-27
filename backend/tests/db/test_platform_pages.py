"""Migrations 0035 and 0036 through their repositories, as `salon_platform`."""


from app.db.roles import DbRole
from app.db.session import Scope
from app.modules.menus import repository as menus
from app.modules.notifications import repository as inbox

from .salon_data import make_salon
from .test_salon_isolation import refused


def test_the_menu_is_seeded_searched_and_counted(admin):
    with admin.transaction(DbRole.PLATFORM, Scope()) as session:
        found = menus.items(
            session, limit=100, offset=0,
            filters=menus.MenuFilters(search="calendar", portal="salon"),
            sort="order", desc=False,
        )
        assert [item.route for item in found] == [
            "/partner/calendar", "/partner/stylist-calendar",
        ]
        total, groups = menus.counts(session, menus.MenuFilters())
        assert total == sum(row[-1] for row in groups)


def test_events_are_listed_and_marked_once(admin, data):
    salon = make_salon(data, approved=False)
    reader = data.user()
    with admin.transaction(DbRole.PLATFORM, Scope(user_id=reader)) as session:
        key = f"salon_pending:{salon.tenant}"
        assert key in [event.key for event in inbox.events(session)]
        inbox.mark_read(session, reader, [key])
        inbox.mark_read(session, reader, [key])
        assert inbox.read_keys(session, reader) == {key}


def test_salon_roles_reach_neither_table(api):
    for role in (DbRole.TENANT, DbRole.CUSTOMER, DbRole.PUBLIC):
        for table in ("menu_items", "notification_reads"):
            refused(api, role, f"SELECT * FROM platform.{table}")
