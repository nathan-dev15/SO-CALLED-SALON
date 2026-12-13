"""Infrastructure health checks."""

from fastapi import APIRouter, Depends

from app.api.access import public
from app.core.errors import AppError

router = APIRouter(prefix="/health", dependencies=[Depends(public)])


def database_ready() -> bool:
    # Fail closed: there is no database connection until S2-03 replaces this with a ping.
    return False


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(database: bool = Depends(database_ready)) -> dict[str, str]:
    if not database:
        raise AppError(503)
    return {"status": "ok"}
