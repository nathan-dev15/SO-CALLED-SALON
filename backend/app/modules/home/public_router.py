"""`GET /public/home-config`: the home page's Super-Admin config, with no session.

No `/api/v1` prefix (design 3), like the other `/public/*` routes. The body is cacheable:
the config changes rarely and the home page is the busiest public page.
"""

from fastapi import APIRouter, Depends, Response

from app.api.access import public
from app.api.services import get_home_config
from app.modules.home.schemas import PublicHomeConfig
from app.modules.home.service import HomeConfig

router = APIRouter(prefix="/public")

CACHE_SECONDS = 60


@router.get("/home-config", dependencies=[Depends(public)])
def home_config(
    response: Response, home: HomeConfig = Depends(get_home_config)
) -> PublicHomeConfig:
    config = home.read()
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return config
