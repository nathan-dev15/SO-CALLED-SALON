"""Reads the public home-page config as `salon_public`.

The one settings row is tiny, so this reads it per request (the route adds a short HTTP
cache) rather than keeping an in-process copy. The singleton always exists in a migrated
database; if it is somehow missing, the product's defaults are returned rather than an error,
so the public home page always has a config to render.
"""

from app.db.roles import DbRole
from app.db.session import Database
from app.modules.home import repository
from app.modules.home.schemas import PublicHomeConfig

DEFAULT_SNOW_ENABLED = True


class HomeConfig:
    def __init__(self, database: Database) -> None:
        self._database = database

    def read(self) -> PublicHomeConfig:
        with self._database.transaction(DbRole.PUBLIC) as session:
            row = repository.home_settings(session)
        snow = DEFAULT_SNOW_ENABLED if row is None else bool(row.home_snow_enabled)
        return PublicHomeConfig(snow_enabled=snow)
