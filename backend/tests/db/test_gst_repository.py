"""The GST repository against PostgreSQL, run as salon_platform with its grants and policies."""

from decimal import Decimal

from app.db.roles import DbRole
from app.modules.gst import repository


def test_codes_are_added_changed_read_and_deleted(admin):
    with admin.transaction(DbRole.PLATFORM) as session:
        code_id = repository.add_code(
            session, code="555701", name="Repo test", description="",
            rate=Decimal("12"), itc_allowed=False, used_for="salon_service", active=True,
        )
    with admin.transaction(DbRole.PLATFORM) as session:
        repository.update_code(session, code_id, rate=Decimal("13"), active=False)
    with admin.transaction(DbRole.PLATFORM) as session:
        code = repository.get_code(session, code_id)
        assert (code.rate, code.active) == (Decimal("13.00"), False)
        assert repository.in_use(session, code_id) is False
    with admin.transaction(DbRole.PLATFORM) as session:
        assert repository.delete_code(session, code_id) is True
        assert repository.delete_code(session, code_id) is False
        assert repository.get_code(session, code_id) is None


def test_the_seeds_filter_by_used_for_and_active(admin):
    with admin.transaction(DbRole.PLATFORM) as session:
        platform_fee = repository.list_codes(session, used_for="platform_fee")
        assert {"998314", "998315"} <= {c.code for c in platform_fee}
        assert all(c.used_for == "platform_fee" for c in platform_fee)
        assert all(c.active for c in repository.list_codes(session, active=True))
