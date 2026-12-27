"""The Super Admin's two offer lists and their writes, run as `salon_platform`."""

from datetime import date
from decimal import Decimal
from uuid import uuid4

from app.db.roles import DbRole
from app.modules.offers import repository as platform
from app.modules.salon_offers import repository as salon

from .salon_data import make_salon
from .test_offers_isolation import eligible, offer

TODAY_SQL = "SELECT (now() AT TIME ZONE 'Asia/Kolkata')::date"


def _campaign(**values):
    return {
        "name": "x", "eligibility": "", "discount_type": "amount", "amount_off": Decimal("10"),
        "percent_off": None, "fixed_price": None, "status": "draft",
        "starts_on": date(2026, 12, 26), "ends_on": date(2027, 1, 25),
    } | values


def test_platform_offers_are_listed_counted_changed_and_deleted(admin, data):
    marker = uuid4().hex[:10]
    salons_offer = offer(data, make_salon(data).tenant, name=f"{marker} salon")
    with admin.transaction(DbRole.PLATFORM) as session:
        before, _ = platform.offer_counts(session, platform.ALL_OFFERS)
        draft = platform.add_offer(session, **_campaign(name=f"{marker} b", eligibility="Zoo"))
        live = platform.add_offer(
            session, **_campaign(name=f"{marker} a", status="active", eligibility="Chennai")
        )

    mine = platform.OfferFilters(search=marker)

    def names(**kwargs):
        with admin.transaction(DbRole.PLATFORM) as session:
            found = platform.offers(session, limit=10, offset=0, **kwargs)
        return [row.name[-1] for row in found]

    assert names(filters=mine, sort="name") == ["a", "b"]
    assert names(filters=mine, sort="eligibility") == ["a", "b"]
    assert names(filters=mine, sort="status", desc=True) == ["b", "a"]
    assert sorted(names(filters=mine, sort="benefit")) == ["a", "b"]
    assert sorted(names(filters=mine, sort="recent")) == ["a", "b"]
    assert names(filters=platform.OfferFilters(search=marker, status="draft")) == ["b"]
    assert names(filters=platform.OfferFilters(search="chennai " + marker)) == []

    with admin.transaction(DbRole.PLATFORM) as session:
        total, groups = platform.offer_counts(session, mine)
        assert total == before + 2
        assert sorted(groups) == [("active", 1), ("draft", 1)]
        # A salon's offer is no platform campaign.
        assert platform.offer(session, salons_offer) is None
        assert platform.delete_draft(session, salons_offer) is False
        assert platform.offer(session, draft, lock=True) is not None
        platform.update_offer(
            session, draft, discount_type="percent", percent_off=Decimal("5"), amount_off=None
        )
        assert platform.offer(session, draft).percent_off == Decimal("5")
        assert platform.delete_draft(session, live) is False
        assert platform.delete_draft(session, draft) is True
        assert platform.offer(session, draft) is None


def test_salon_offers_are_listed_filtered_and_blocked(admin, data, su):
    today = su.execute(TODAY_SQL).fetchone()[0]
    a, b = make_salon(data), make_salon(data)
    marker = uuid4().hex[:10]
    running = offer(data, a.tenant, name=f"{marker} a", first=-1, last=5)
    eligible(data, a.tenant, running, a.service)
    upcoming = offer(data, b.tenant, name=f"{marker} b", first=2, last=9)
    offer(data, b.tenant, name=f"{marker} c", first=-9, last=-2, status="paused")
    offer(data, None, name=f"{marker} platform")
    a_name = data.scalar("SELECT name FROM salon.tenants WHERE id = %s", (a.tenant,))

    def filters(**values):
        return salon.OfferFilters(search=marker, **values)

    def listed(**kwargs):
        with admin.transaction(DbRole.PLATFORM) as session:
            return salon.offers(session, limit=10, offset=0, today=today, **kwargs)

    def names(**kwargs):
        return [row.name[-1] for row in listed(**kwargs)]

    assert names(filters=filters(), sort="name") == ["a", "b", "c"]
    for sort in ("salon", "price", "validity", "status", "recent"):
        assert sorted(names(filters=filters(), sort=sort, desc=True)) == ["a", "b", "c"]
    assert names(filters=filters(validity="running")) == ["a"]
    assert names(filters=filters(validity="upcoming")) == ["b"]
    assert names(filters=filters(validity="expired")) == ["c"]
    assert names(filters=filters(status="paused")) == ["c"]
    assert names(filters=filters(salon=a_name)) == ["a"]
    assert names(filters=salon.OfferFilters(search=a_name)) == ["a"]
    [first] = listed(filters=filters(salon=a_name))
    assert (first.salon_name, first.services) == (a_name, "Haircut")

    with admin.transaction(DbRole.PLATFORM) as session:
        salon.set_moderation(session, upcoming, "blocked")
    assert names(filters=filters(status="blocked")) == ["b"]
    assert names(filters=filters(status="active")) == ["a"]
    with admin.transaction(DbRole.PLATFORM) as session:
        found = salon.offer(session, upcoming, lock=True)
        assert (found.moderation, found.tenant_id) == ("blocked", b.tenant)
        total, groups = salon.offer_counts(session, filters(), today)
        assert total >= 3
        assert ("blocked", found.salon_name, "upcoming", 1) in groups
        platform_id = data.scalar(
            "SELECT id FROM marketing.offers WHERE name = %s", (f"{marker} platform",)
        )
        assert salon.offer(session, platform_id) is None
