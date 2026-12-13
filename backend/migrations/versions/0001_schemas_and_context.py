"""Schemas, default privileges and the context helper functions.

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMAS = ("app", "identity", "salon", "booking", "platform", "audit", "messaging")

# Every role that will ever evaluate a row security policy.
CONTEXT_ROLES = (
    "salon_public, salon_auth, salon_tenant, salon_stylist, salon_customer,"
    " salon_ratelimit, salon_platform, salon_worker, salon_operator"
)


def upgrade() -> None:
    # Functions are executable by PUBLIC unless this default is removed for the owner.
    op.execute("ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC")
    for schema in SCHEMAS:
        op.execute(f"CREATE SCHEMA {schema}")

    op.execute(f"GRANT USAGE ON SCHEMA app TO {CONTEXT_ROLES}")
    for name, setting in (
        ("current_user_id", "app.user_id"),
        ("current_tenant_id", "app.tenant_id"),
        ("current_stylist_id", "app.stylist_id"),
    ):
        # Unset gives NULL; after SET LOCAL a custom setting reverts to ''. Both match no row.
        op.execute(
            f"""
            CREATE FUNCTION app.{name}() RETURNS uuid LANGUAGE sql STABLE
            RETURN nullif(current_setting('{setting}', true), '')::uuid
            """
        )
        op.execute(f"GRANT EXECUTE ON FUNCTION app.{name}() TO {CONTEXT_ROLES}")

    op.execute(
        """
        CREATE FUNCTION app.set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.updated_at = clock_timestamp();
            RETURN NEW;
        END $$
        """
    )


def downgrade() -> None:
    for function in ("set_updated_at", "current_stylist_id", "current_tenant_id", "current_user_id"):
        op.execute(f"DROP FUNCTION app.{function}()")
    for schema in reversed(SCHEMAS):
        op.execute(f"DROP SCHEMA {schema}")  # fails rather than removing anything unexpected
    op.execute("ALTER DEFAULT PRIVILEGES GRANT EXECUTE ON FUNCTIONS TO PUBLIC")
