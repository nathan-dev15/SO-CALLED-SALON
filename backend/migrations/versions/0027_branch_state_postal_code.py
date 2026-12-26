"""A salon's address gains its state and PIN code.

The Super Admin records both when creating a salon. Reading and inserting are
already covered by the table grants; only the platform's column update is added.

Revision ID: 0027
Revises: 0026
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE salon.branches ADD COLUMN state text NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE salon.branches ADD COLUMN postal_code text NOT NULL DEFAULT ''")
    op.execute("GRANT UPDATE (state, postal_code) ON salon.branches TO salon_platform")


def downgrade() -> None:
    op.execute("ALTER TABLE salon.branches DROP COLUMN postal_code")
    op.execute("ALTER TABLE salon.branches DROP COLUMN state")
