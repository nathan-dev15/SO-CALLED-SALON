"""`GET /public/salons` and `/public/salons/{salon_id}`: no `/api/v1` prefix (design 3, contract).

The list pages with the management convention (`limit`, opaque `cursor`; design 7.3), but its
body stays the bare `Salon[]` the marketplace validates, so the next page's cursor travels in
the `X-Next-Cursor` header instead of an envelope.

Paging is opt-in: a request with neither parameter answers with every listed salon, as it did
before. The marketplace sends no query and reads no headers, so a default limit would have
silently dropped salons past the first page from the one listing customers browse.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.access import public
from app.api.services import get_caller, get_listing
from app.core.caller import Caller
from app.core.errors import AppError
from app.core.paging import Page, optional_page
from app.modules.salons.public import CACHE_SECONDS, PublicListing
from app.modules.salons.public_schemas import PublicSalon

router = APIRouter(prefix="/public")

NEXT_CURSOR_HEADER = "X-Next-Cursor"

# Declared so the schema says what the contract says, not only `docs/API_CONTRACT.md`.
_PAGED = {
    200: {
        "headers": {
            NEXT_CURSOR_HEADER: {
                "description": (
                    "Cursor for the next page. Sent only when `limit` or `cursor` was given"
                    " and more salons follow; absent on the last page and when paging was not"
                    " asked for."
                ),
                "schema": {"type": "string"},
            }
        }
    }
}


def _cacheable(response: Response) -> None:
    """The one exception to the `no-store` default (design 3)."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"


@router.get("/salons", dependencies=[Depends(public)], responses=_PAGED)
def salons(
    response: Response,
    caller: Caller = Depends(get_caller),
    paging: Page | None = Depends(optional_page),
    listing: PublicListing = Depends(get_listing),
) -> list[PublicSalon]:
    listed, next_cursor = listing.page(caller.client_ip, paging)
    _cacheable(response)
    if next_cursor:
        response.headers[NEXT_CURSOR_HEADER] = next_cursor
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
