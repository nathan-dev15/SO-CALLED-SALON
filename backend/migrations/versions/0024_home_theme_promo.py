"""Home-page config v2: accent colour, hero style and promo-banner upload reference.

Adds to the platform settings singleton:
  * home_theme_accent         text, default the brand accent '#d9f76e'. A CHECK keeps it a
                              3- or 6-digit hex colour, so a bad value is refused at the row.
  * home_hero_style           text, default 'light'. A CHECK restricts it to 'light'|'dark'.
  * home_promo_banner_upload_id  uuid, nullable. The id of an uploaded image in files.uploads;
                              no bytes live here. No foreign key: uploads are never deleted
                              yet (app/modules/admin/service.py), and the public read already
                              resolves only ready image uploads, treating any other id as none.

salon_platform may write the three columns (column-level UPDATE, like the rest of the row).
salon_public may read them under the policy added in migration 0023, so the public
GET /public/home-config can serve the theme without a session.

Revision ID: 0024
Revises: 0023
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

UP = (
    "ALTER TABLE platform.settings"
    " ADD COLUMN home_theme_accent text NOT NULL DEFAULT '#d9f76e',"
    " ADD COLUMN home_hero_style text NOT NULL DEFAULT 'light',"
    " ADD COLUMN home_promo_banner_upload_id uuid",
    "ALTER TABLE platform.settings ADD CONSTRAINT settings_home_theme_accent_hex"
    " CHECK (home_theme_accent ~ '^#([0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$')",
    "ALTER TABLE platform.settings ADD CONSTRAINT settings_home_hero_style"
    " CHECK (home_hero_style IN ('light', 'dark'))",
    "GRANT UPDATE (home_theme_accent, home_hero_style, home_promo_banner_upload_id)"
    " ON platform.settings TO salon_platform",
    "GRANT SELECT (home_theme_accent, home_hero_style, home_promo_banner_upload_id)"
    " ON platform.settings TO salon_public",
)

DOWN = (
    "REVOKE SELECT (home_theme_accent, home_hero_style, home_promo_banner_upload_id)"
    " ON platform.settings FROM salon_public",
    "REVOKE UPDATE (home_theme_accent, home_hero_style, home_promo_banner_upload_id)"
    " ON platform.settings FROM salon_platform",
    "ALTER TABLE platform.settings DROP CONSTRAINT settings_home_hero_style",
    "ALTER TABLE platform.settings DROP CONSTRAINT settings_home_theme_accent_hex",
    "ALTER TABLE platform.settings"
    " DROP COLUMN home_promo_banner_upload_id,"
    " DROP COLUMN home_hero_style,"
    " DROP COLUMN home_theme_accent",
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for statement in UP:
        _run(statement)


def downgrade() -> None:
    for statement in DOWN:
        _run(statement)
