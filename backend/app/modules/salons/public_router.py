"""`GET /public/salons`: no `/api/v1` prefix (design 3, contract)."""

from fastapi import APIRouter, Depends, Request, Response

from app.api.access import public
from app.api.services import get_caller, get_services
from app.core.caller import Caller
from app.core.errors import AppError
from app.modules.salons.public import CACHE_SECONDS
from app.modules.salons.public_schemas import PublicSalon

router = APIRouter(prefix="/public")


@router.get("/salons", dependencies=[Depends(public)])
def salons(
    request: Request, response: Response, caller: Caller = Depends(get_caller)
) -> list[PublicSalon]:
    services = get_services(request)
    if services is None or services.listing is None:
        raise AppError(503)
    listed = services.listing.salons(caller.client_ip)
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return listed
