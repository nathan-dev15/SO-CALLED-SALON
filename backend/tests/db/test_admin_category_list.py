"""The Super Admin's category list, run as `salon_platform`."""

from uuid import uuid4

from app.db.roles import DbRole
from app.modules.admin import repository

_only = repository.CategoryFilters


def test_the_list_searches_filters_sorts_and_counts(admin):
    marker = uuid4().hex[:10]
    with admin.transaction(DbRole.PLATFORM) as session:
        before, _ = repository.category_counts(session, repository.ALL_CATEGORIES)
        for name in ("b", "a"):
            repository.add_category(session, name=f"{marker} {name}", description="x")
        retired = repository.add_category(session, name=f"{marker} c", description="x")
        repository.update_category(session, retired, active=False)

    def names(**kwargs):
        with admin.transaction(DbRole.PLATFORM) as session:
            found = repository.categories(session, limit=10, offset=0, **kwargs)
        return [row.name[-1] for row in found]

    mine = _only(search=marker)
    assert names(filters=mine) == ["a", "b", "c"]
    assert names(filters=mine, desc=True) == ["c", "b", "a"]
    assert names(filters=mine, sort="status") == ["a", "b", "c"]
    assert names(filters=mine, sort="status", desc=True) == ["c", "a", "b"]
    for sort in ("services", "recent"):
        assert sorted(names(filters=mine, sort=sort)) == ["a", "b", "c"]
    assert names(filters=_only(search=marker, status="retired")) == ["c"]
    assert names(filters=_only(search=marker, usage="used")) == []
    assert len(names(filters=_only(search=marker, usage="unused"))) == 3
    with admin.transaction(DbRole.PLATFORM) as session:
        total, groups = repository.category_counts(session, mine)
    assert total == before + 3
    assert sorted(groups) == [("active", "unused", 2), ("retired", "unused", 1)]
