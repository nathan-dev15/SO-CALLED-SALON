"""The fee repository against PostgreSQL, run as `salon_platform` with its grants and policies."""

from decimal import Decimal
from uuid import uuid4

from app.db.roles import DbRole
from app.modules.fees import repository


def test_slabs_are_added_changed_and_deleted(admin):
    amount = Decimal("7100.00")
    with admin.transaction(DbRole.PLATFORM) as session:
        slab_id = repository.add_slab(session, from_amount=amount, fee=Decimal("60"))
    with admin.transaction(DbRole.PLATFORM) as session:
        repository.update_slab(session, slab_id, from_amount=Decimal("7200"), fee=Decimal("65"))
    with admin.transaction(DbRole.PLATFORM) as session:
        slab = repository.get_slab(session, slab_id)
        assert (slab.from_amount, slab.fee) == (Decimal("7200.00"), Decimal("65.00"))
        starts = [s.from_amount for s in repository.list_slabs(session)]
        assert starts == sorted(starts) and starts[0] == 0
    with admin.transaction(DbRole.PLATFORM) as session:
        assert repository.delete_slab(session, slab_id) is True
        assert repository.delete_slab(session, slab_id) is False
        assert repository.get_slab(session, slab_id) is None
        assert repository.get_slab(session, uuid4()) is None


def test_the_zero_slab_is_not_deleted(admin):
    with admin.transaction(DbRole.PLATFORM) as session:
        zero = repository.list_slabs(session)[0]
        assert repository.delete_slab(session, zero.id) is False


def test_the_waiver_is_read_and_switched(admin):
    with admin.transaction(DbRole.PLATFORM) as session:
        before = repository.launch_waiver(session)
    for on in (not before, before):
        with admin.transaction(DbRole.PLATFORM) as session:
            assert repository.set_launch_waiver(session, on) is True
        with admin.transaction(DbRole.PLATFORM) as session:
            assert repository.launch_waiver(session) is on
