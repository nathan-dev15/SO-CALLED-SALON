"""Super Admin may delete its own draft campaigns in `marketing.offers`.

Only a draft with no tenant: an offer that has been active stays on record, and a salon's
offer is blocked, never deleted.

Revision ID: 0032
Revises: 0031
"""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

POLICY = "offers_salon_platform_delete"


def upgrade() -> None:
    op.execute(
        f"CREATE POLICY {POLICY} ON marketing.offers FOR DELETE TO salon_platform"
        " USING (tenant_id IS NULL AND status = 'draft')"
    )
    op.execute("GRANT DELETE ON marketing.offers TO salon_platform")


def downgrade() -> None:
    op.execute("REVOKE DELETE ON marketing.offers FROM salon_platform")
    op.execute(f"DROP POLICY {POLICY} ON marketing.offers")
