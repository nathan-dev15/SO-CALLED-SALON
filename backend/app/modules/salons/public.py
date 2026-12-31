"""The marketplace list, cached in the process for 60 seconds (design 7.1).

A branch is listed when it has a city, at least one stylist and at least one service in an
active category, and its business is approved and not suspended. An approval or suspension
therefore shows within the cache time.

`page` serves one window of that list and `salon` one entry of it, both from the same cache and
the same ordering, so a caller that wants one salon does not download the whole catalogue.
"""

import logging
import threading
from collections import defaultdict
from collections.abc import Callable, Mapping
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from app.core.paging import Page
from app.core.rate_limit import PUBLIC_IP, PUBLIC_SALON_IP, Limit, RateLimiter
from app.db.roles import DbRole
from app.db.session import Database
from app.modules.salons import public_repository as repository
from app.modules.salons.public_schemas import PublicSalon, PublicService, PublicStylist
from app.modules.uploads.service import UploadService

logger = logging.getLogger("app.salons")

CACHE_SECONDS = 60


class PublicListing:
    def __init__(
        self,
        database: Database,
        limiter: RateLimiter,
        clock: Callable[[], float],
        uploads: UploadService | None = None,
    ) -> None:
        """Without `uploads` (switched off in the settings) no salon has an image."""
        self._database = database
        self._limiter = limiter
        self._clock = clock
        self._uploads = uploads
        self._lock = threading.Lock()  # one refresh at a time
        self._cached: list[PublicSalon] = []
        self._expires = float("-inf")

    def salons(self, client_ip: str | None, limit: Limit = PUBLIC_IP) -> list[PublicSalon]:
        if client_ip:
            self._limiter.count([(limit, client_ip)])
        with self._lock:
            now = self._clock()
            if now >= self._expires:
                self._cached = self._load()
                self._expires = now + CACHE_SECONDS
            return self._cached

    def page(
        self, client_ip: str | None, paging: Page | None
    ) -> tuple[list[PublicSalon], str | None]:
        """One window of the list, in its stable order, and the cursor for the next (design 7.3).

        `paging` is None for a caller that asked for none: the marketplace was built before
        paging existed and reads no header, so it keeps receiving every listed salon.
        """
        listed = self.salons(client_ip)
        if paging is None:
            return listed, None
        window = listed[paging.offset : paging.offset + paging.limit + 1]
        return window[: paging.limit], paging.next_cursor(window)

    def salon(self, client_ip: str | None, salon_id: str) -> PublicSalon | None:
        """One listed branch, or None.

        A branch that is not listed is not in the list at all, so an unapproved, suspended or
        inactive salon answers exactly as an id that never existed does (isolation rule T8).
        """
        listed = self.salons(client_ip, PUBLIC_SALON_IP)
        return next((salon for salon in listed if salon.id == salon_id), None)

    def _load(self) -> list[PublicSalon]:
        with self._database.transaction(DbRole.PUBLIC) as session:
            branches = repository.branches(session)
            services = repository.services(session)
            stylists = repository.stylists(session)
        return assemble(branches, services, stylists, self._image_urls(branches))

    def _image_urls(self, branches) -> dict[UUID, str]:
        """The addresses of every logo and banner, read together.

        In a transaction of its own: an error would abort the one that reads the salons, and
        customers can do without pictures but not without the list.
        """
        wanted = {
            upload_id
            for branch in branches
            for upload_id in (branch.logo_upload_id, branch.banner_upload_id)
            if upload_id
        }
        if not wanted or self._uploads is None:
            return {}
        try:
            return self._uploads.public_image_urls(wanted)
        except SQLAlchemyError as error:
            logger.error("Salon images could not be read", exc_info=error)
            return {}


def assemble(
    branches, services, stylists, images: Mapping[UUID, str] | None = None
) -> list[PublicSalon]:
    """Branch `address`, `phone` and `description` fall back to the business's own.

    `images` maps an upload id to its address; an id that is not in it is no image.
    """
    images = images or {}
    offered = defaultdict(list)
    for row in services:
        offered[row.tenant_id].append(
            PublicService(
                id=str(row.id),
                name=row.name,
                category=row.category,
                price=float(row.price),
                price_varies=row.price_varies,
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
            logo_url=images.get(branch.logo_upload_id),
            banner_url=images.get(branch.banner_upload_id),
            services=offered[branch.tenant_id],
            stylists=working[branch.id],
        )
        for branch in branches
        if branch.city and offered.get(branch.tenant_id) and working.get(branch.id)
    ]
