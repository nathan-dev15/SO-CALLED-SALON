"""Infrastructure health checks."""


from fastapi import APIRouter, Depends, Request

from app.api.access import public
from app.api.services import get_services

from app.core.errors import AppError

router = APIRouter(prefix="/health", dependencies=[Depends(public)])



def database_ready(request: Request) -> bool:
    """Both pools answer. Not configured counts as not ready."""
    services = get_services(request)
    pools = (services.api, services.admin) if services else (None,)
    return all(pool is not None and pool.ping() for pool in pools)


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(database: bool = Depends(database_ready)) -> dict[str, str]:
    if not database:
        raise AppError(503)
    return {"status": "ok"}
