"""Platform settings singleton and tenant rejected_at column.

Adds:
  platform.settings — holds global platform defaults (hold_minutes, max_sessions).
  salon.tenants.rejected_at — timestamptz nullable; set when a salon is rejected.

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

UP = """
-- ── platform.settings singleton ─────────────────────────────────────────────
CREATE TABLE platform.settings (
    id          text        NOT NULL DEFAULT 'platform',
    hold_minutes  int       NOT NULL DEFAULT 15,
    max_sessions  int       NOT NULL DEFAULT 5,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT settings_pkey PRIMARY KEY (id),
    CONSTRAINT settings_singleton CHECK (id = 'platform')
);

INSERT INTO platform.settings DEFAULT VALUES;

ALTER TABLE platform.settings ENABLE ROW LEVEL SECURITY;

-- Only platform admins can read or update settings
CREATE POLICY settings_platform_read ON platform.settings
    FOR SELECT TO salon_platform USING (true);

CREATE POLICY settings_platform_write ON platform.settings
    FOR UPDATE TO salon_platform USING (true) WITH CHECK (true);

GRANT SELECT, UPDATE ON platform.settings TO salon_platform;

-- ── salon.tenants.rejected_at ─────────────────────────────────────────────
ALTER TABLE salon.tenants
    ADD COLUMN rejected_at timestamptz;
"""

DOWN = """
ALTER TABLE salon.tenants DROP COLUMN IF EXISTS rejected_at;
DROP TABLE IF EXISTS platform.settings;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
