"""A Super Admin manages their own account: name, phone, picture and password.

Passwords of Super Admin accounts stay closed to the sign-in role (0002). This
grants salon_platform its own row only: it can read and replace its own password
hash and edit its own name, phone and picture, never another account's.

Revision ID: 0026
Revises: 0025
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

OWN_USER = "user_id = app.current_user_id()"
OWN_ID = "id = app.current_user_id()"


def upgrade() -> None:
    op.execute("ALTER TABLE identity.users ADD COLUMN avatar_upload_id uuid")
    op.execute(
        "CREATE POLICY users_platform_update_self ON identity.users"
        f" FOR UPDATE TO salon_platform USING ({OWN_ID}) WITH CHECK ({OWN_ID})"
    )
    op.execute("GRANT UPDATE (name, phone, avatar_upload_id) ON identity.users TO salon_platform")
    op.execute(
        "CREATE POLICY credentials_platform_select_self ON identity.credentials"
        f" FOR SELECT TO salon_platform USING ({OWN_USER})"
    )
    op.execute(
        "CREATE POLICY credentials_platform_update_self ON identity.credentials"
        f" FOR UPDATE TO salon_platform USING ({OWN_USER}) WITH CHECK ({OWN_USER})"
    )
    op.execute("GRANT SELECT (user_id, password_hash) ON identity.credentials TO salon_platform")
    op.execute("GRANT UPDATE (password_hash) ON identity.credentials TO salon_platform")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (password_hash) ON identity.credentials FROM salon_platform")
    op.execute("REVOKE SELECT (user_id, password_hash) ON identity.credentials FROM salon_platform")
    op.execute("DROP POLICY credentials_platform_update_self ON identity.credentials")
    op.execute("DROP POLICY credentials_platform_select_self ON identity.credentials")
    op.execute(
        "REVOKE UPDATE (name, phone, avatar_upload_id) ON identity.users FROM salon_platform"
    )
    op.execute("DROP POLICY users_platform_update_self ON identity.users")
    op.execute("ALTER TABLE identity.users DROP COLUMN avatar_upload_id")
