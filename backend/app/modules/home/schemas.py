"""Response shape of the public home-page config (GET /public/home-config)."""

from pydantic import BaseModel


class PublicHomeConfig(BaseModel):
    """What the home page needs before any session: only the snow toggle in v1."""

    snow_enabled: bool
