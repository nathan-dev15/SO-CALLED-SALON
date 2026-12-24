"""`GET /public/salons` and `/public/salons/{salon_id}`.

Neither has the `/api/v1` prefix (design 3, contract).
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.access import public
from app.api.services import get_caller, get_listing
from app.core.caller import Caller
from app.core.errors import AppError
from app.modules.salons.public import CACHE_SECONDS, PublicListing
from app.modules.salons.public_schemas import PublicSalon

router = APIRouter(prefix="/public")


def _cacheable(response: Response) -> None:
    """The one exception to the `no-store` default (design 3)."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"


@router.get("/salons", dependencies=[Depends(public)])
def salons(
    response: Response,
    caller: Caller = Depends(get_caller),
    listing: PublicListing = Depends(get_listing),
) -> list[PublicSalon]:
    listed = listing.salons(caller.client_ip)
    _cacheable(response)
    return listed


@router.get("/salons/{salon_id}", dependencies=[Depends(public)])
def salon(
    salon_id: UUID,
    response: Response,
    caller: Caller = Depends(get_caller),
    listing: PublicListing = Depends(get_listing),
) -> PublicSalon:
    """`salon_id` is a branch id, as in the list. Unknown and unlisted both answer 404 (T8)."""
    found = listing.salon(caller.client_ip, str(salon_id))
    if found is None:
        raise AppError(404)
    _cacheable(response)
    return found
