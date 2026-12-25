"""A Super Admin may upload the home-page banner.

salon_platform could only read files.uploads (0020). It may now add a pending
row it owns and complete that row, the same owner rule as the other uploader
roles. Its read-everything policy stays as it was.

Revision ID: 0025
Revises: 0024
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

OWN = "user_id = app.current_user_id()"


def upgrade() -> None:
    op.execute(
        "CREATE POLICY uploads_platform_insert ON files.uploads"
        f" FOR INSERT TO salon_platform WITH CHECK ({OWN} AND status = 'pending')"
    )
    op.execute(
        "CREATE POLICY uploads_platform_update ON files.uploads"
        f" FOR UPDATE TO salon_platform USING ({OWN}) WITH CHECK ({OWN})"
    )
    op.execute("GRANT INSERT ON files.uploads TO salon_platform")
    op.execute("GRANT UPDATE (s3_key, size, status) ON files.uploads TO salon_platform")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (s3_key, size, status) ON files.uploads FROM salon_platform")
    op.execute("REVOKE INSERT ON files.uploads FROM salon_platform")
    op.execute("DROP POLICY uploads_platform_update ON files.uploads")
    op.execute("DROP POLICY uploads_platform_insert ON files.uploads")
