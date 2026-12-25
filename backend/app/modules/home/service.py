"""Reads the public home-page config as `salon_public`.

The one settings row is tiny, so this reads it per request (the route adds a short HTTP
cache) rather than keeping an in-process copy. The singleton always exists in a migrated
database; if it is somehow missing, the product's defaults are returned rather than an error,
so the public home page always has a config to render.

The promo banner is stored only as an upload id. It is resolved to a public URL through the
uploads service, which confirms the file is a ready, publicly readable image before handing
out its URL; a missing, unready, non-image or unset id simply leaves the banner null.
"""

from uuid import UUID

from app.db.roles import DbRole
from app.db.session import Database
from app.modules.home import repository
from app.modules.home.schemas import HomeTheme, PublicHomeConfig
from app.modules.uploads.service import UploadService

DEFAULT_SNOW_ENABLED = True
DEFAULT_ACCENT = "#d9f76e"  # the brand accent
DEFAULT_HERO_STYLE = "light"


class HomeConfig:
    def __init__(self, database: Database, uploads: UploadService | None = None) -> None:
        self._database = database
        self._uploads = uploads

    def read(self) -> PublicHomeConfig:
        with self._database.transaction(DbRole.PUBLIC) as session:
            row = repository.home_settings(session)
        if row is None:
            return PublicHomeConfig(
                snow_enabled=DEFAULT_SNOW_ENABLED,
                theme=HomeTheme(accent=DEFAULT_ACCENT, hero_style=DEFAULT_HERO_STYLE),
                promo_banner_url=None,
            )
        return PublicHomeConfig(
            snow_enabled=bool(row.home_snow_enabled),
            theme=HomeTheme(accent=row.home_theme_accent, hero_style=row.home_hero_style),
            promo_banner_url=self._promo_banner_url(row.home_promo_banner_upload_id),
        )

    def _promo_banner_url(self, upload_id: UUID | None) -> str | None:
        if upload_id is None or self._uploads is None:
            return None
        return self._uploads.public_image_url(upload_id)
