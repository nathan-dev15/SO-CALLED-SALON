"""Reads the home-page config from the platform settings singleton, as `salon_public`.

Only the columns the public role is granted (migration 0023) are selected: never the
booking or session defaults on the same row.
"""

from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from app.db.models.catalogue import Settings


def home_settings(session: Session) -> Row | None:
    """The one `platform` row's home-page columns, or None if the singleton is missing."""
    return session.execute(
        select(
            Settings.home_snow_enabled,
            Settings.home_theme_accent,
            Settings.home_hero_style,
            Settings.home_promo_banner_upload_id,
        ).where(Settings.id == "platform")
    ).first()
