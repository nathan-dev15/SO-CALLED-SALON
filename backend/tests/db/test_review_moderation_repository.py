"""The review moderation repository, run as `salon_platform` against the real grants."""

from uuid import uuid4

from app.db.roles import DbRole
from app.modules.reviews import repository


def test_reviews_are_listed_filtered_sorted_and_hidden(admin, data, su):
    marker = uuid4().hex[:10]
    salon = data.tenant()
    customer = data.user(name=f"Customer {marker}")
    ids = {}
    for word, rating, age in (("old", 5, "2 days"), ("new", 2, "1 day")):
        ids[word] = data.scalar(
            "INSERT INTO salon.reviews (tenant_id, customer_user_id, rating, body, created_at)"
            " VALUES (%s, %s, %s, %s, now() - %s::interval) RETURNING id",
            (salon, customer, rating, f"{word} {marker}", age),
        )
    salon_name = data.scalar("SELECT name FROM salon.tenants WHERE id = %s", (salon,))
    mine = repository.ReviewFilters(search=marker)

    def words(filters=mine, **kwargs):
        with admin.transaction(DbRole.PLATFORM) as session:
            found = repository.reviews(session, limit=10, offset=0, filters=filters, **kwargs)
        return [row.body.split()[0] for row in found]

    assert words() == ["new", "old"]
    assert words(desc=True) == ["old", "new"]
    assert words(sort="rating") == ["new", "old"]
    for sort in ("salon", "customer", "status"):
        assert sorted(words(sort=sort)) == ["new", "old"]
    assert words(repository.ReviewFilters(search=salon_name)) == ["new", "old"]
    assert words(repository.ReviewFilters(marker, rating="5")) == ["old"]
    assert words(repository.ReviewFilters(marker, salon=salon_name)) == ["new", "old"]

    with admin.transaction(DbRole.PLATFORM) as session:
        repository.set_status(session, ids["old"], "hidden")
    with admin.transaction(DbRole.PLATFORM) as session:
        found = repository.review(session, ids["old"])
        total, groups = repository.review_counts(session, mine)
        assert repository.review(session, uuid4()) is None
    assert (found.status, found.tenant_id, found.salon_name, found.customer_name) == (
        "hidden", salon, salon_name, f"Customer {marker}"
    )
    assert total >= 2
    assert sorted(groups) == [("hidden", "5", salon_name, 1), ("visible", "2", salon_name, 1)]
    assert words(repository.ReviewFilters(marker, status="hidden")) == ["old"]
