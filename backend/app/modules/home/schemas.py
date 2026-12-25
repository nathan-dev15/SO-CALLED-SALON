"""Response shape of the public home-page config (GET /public/home-config)."""

from pydantic import BaseModel


class HomeTheme(BaseModel):
    accent: str  # a 3- or 6-digit hex colour, e.g. #d9f76e
    hero_style: str  # "light" or "dark"


class PublicHomeConfig(BaseModel):
    """What the home page needs before any session: the snow toggle, the theme, and the
    public URL of the promo banner image (null when none is set or it cannot be resolved)."""

    snow_enabled: bool
    theme: HomeTheme
    promo_banner_url: str | None = None
