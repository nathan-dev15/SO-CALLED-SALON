"""The campaign drafts repository, run as `salon_platform` against the real grants."""

from uuid import uuid4

from app.db.roles import DbRole
from app.modules.campaigns import repository


def test_drafts_are_added_listed_changed_and_deleted(admin):
    marker = uuid4().hex[:10]
    config = {"services": "Cut", "visits": 3, "price": "300.00"}
    with admin.transaction(DbRole.PLATFORM) as session:
        before, _ = repository.draft_counts(session, repository.ALL_DRAFTS)
        ids = [
            repository.add_draft(session, kind=kind, name=f"{marker} {name}", config=config)
            for name, kind in (("b", "package"), ("a", "sponsored"), ("c", "package"))
        ]
        assert repository.has_referral(session)  # the seed

    mine = repository.DraftFilters(search=marker)

    def names(filters=mine, **kwargs):
        with admin.transaction(DbRole.PLATFORM) as session:
            found = repository.drafts(session, limit=10, offset=0, filters=filters, **kwargs)
        return [row.name[-1] for row in found]

    assert names(sort="name") == ["a", "b", "c"]
    assert names(sort="name", desc=True) == ["c", "b", "a"]
    assert names(sort="kind")[-1] == "a"
    assert sorted(names(sort="recent")) == ["a", "b", "c"]
    assert names(repository.DraftFilters(marker, "sponsored")) == ["a"]
    with admin.transaction(DbRole.PLATFORM) as session:
        total, groups = repository.draft_counts(session, mine)
    assert total == before + 3
    assert sorted(groups) == [("package", 2), ("sponsored", 1)]

    with admin.transaction(DbRole.PLATFORM) as session:
        changed = repository.update_draft(
            session, ids[0], name=f"{marker} z", config={**config, "visits": 4}
        )
        assert (changed.name[-1], changed.config["visits"]) == ("z", 4)
    with admin.transaction(DbRole.PLATFORM) as session:
        for draft_id in ids:
            repository.delete_draft(session, draft_id)
    with admin.transaction(DbRole.PLATFORM) as session:
        assert repository.draft(session, ids[0]) is None
    assert names() == []
