"""The marketplace list, cached in the process for 60 seconds (design 7.1).

A branch is listed when it has a city, at least one stylist and at least one service in an
active category, and its business is approved and not suspended. An approval or suspension
therefore shows within the cache time.

`page` serves one window of that list and `salon` one entry of it, both from the same cache and
the same ordering, so a caller that wants one salon does not download the whole catalogue.
"""

import threading
from collections import defaultdict
from collections.abc import Callable

from app.core.caller import Caller
from app.core.paging import Page
from app.core.rate_limit import PUBLIC_IP, PUBLIC_IP_KEYLESS, RateLimiter
from app.db.roles import DbRole
from app.db.session import Database
from app.modules.salons import public_repository as repository
from app.modules.salons.public_schemas import PublicSalon, PublicService, PublicStylist

CACHE_SECONDS = 60


class PublicListing:
    def __init__(
        self, database: Database, limiter: RateLimiter, clock: Callable[[], float]
    ) -> None:
        self._database = database
        self._limiter = limiter
        self._clock = clock
        self._lock = threading.Lock()  # one refresh at a time
        self._cached: list[PublicSalon] = []
        self._expires = float("-inf")

    def salons(self, caller: Caller) -> list[PublicSalon]:
        if caller.limit_ip:  # keyless callers are metered on the peer, not skipped
            limit = PUBLIC_IP if caller.trusted else PUBLIC_IP_KEYLESS
            self._limiter.count([(limit, caller.limit_ip)])
        with self._lock:
            now = self._clock()
            if now >= self._expires:
                self._cached = self._load()
                self._expires = now + CACHE_SECONDS
            return self._cached

    def page(self, caller: Caller, paging: Page | None) -> tuple[list[PublicSalon], str | None]:
        """One window of the list, in its stable order, and the cursor for the next (design 7.3).

        `paging` is None for a caller that asked for none: the marketplace was built before
        paging existed and reads no header, so it keeps receiving every listed salon.
        """
        listed = self.salons(caller)
        if paging is None:
            return listed, None
        window = listed[paging.offset : paging.offset + paging.limit + 1]
        return window[: paging.limit], paging.next_cursor(window)

    def salon(self, caller: Caller, salon_id: str) -> PublicSalon | None:
        """One listed branch, or None.

        A branch that is not listed is not in the list at all, so an unapproved, suspended or
        inactive salon answers exactly as an id that never existed does (isolation rule T8).
        """
        return next((salon for salon in self.salons(caller) if salon.id == salon_id), None)

    def _load(self) -> list[PublicSalon]:
        with self._database.transaction(DbRole.PUBLIC) as session:
            branches = repository.branches(session)
            services = repository.services(session)
            stylists = repository.stylists(session)
        return assemble(branches, services, stylists)


def assemble(branches, services, stylists) -> list[PublicSalon]:
    """Branch `address`, `phone` and `description` fall back to the business's own."""
    offered = defaultdict(list)
    for row in services:
        offered[row.tenant_id].append(
            PublicService(
                id=str(row.id),
                name=row.name,
                category=row.category,
                price=float(row.price),
                minutes=row.duration_minutes,
            )
        )
    working = defaultdict(list)
    for row in stylists:
        working[row.branch_id].append(
            PublicStylist(
                id=str(row.id), name=row.display_name, specialty=row.specialty, bio=row.bio
            )
        )
    return [
        PublicSalon(
            id=str(branch.id),
            name=branch.tenant_name,
            city=branch.city,
            area=branch.area,
            address=branch.address or branch.tenant_address,
            phone=branch.phone or branch.tenant_phone,
            description=branch.description or branch.tenant_description,
            rating=None,
            services=offered[branch.tenant_id],
            stylists=working[branch.id],
        )
        for branch in branches
        if branch.city and offered.get(branch.tenant_id) and working.get(branch.id)
    ]
