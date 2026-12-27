"""Owner onboarding: a code that proves the email, and a password that must be replaced.

`identity.email_codes` holds only a hash. The sign-in role asks for and checks codes, the email
worker makes them when it sends them. `identity.credentials` gains `must_change` and the time a
temporary password dies. The platform may not activate a membership or read credentials, so
two narrow functions do those two things.

Revision ID: 0037
Revises: 0036
"""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

BOOKING = "'booking_confirmed', 'booking_rescheduled', 'booking_cancelled'"
ACCOUNT = "'invitation', 'email_verification', 'password_reset', 'account_exists'"
SALON = "'salon_rejected', 'salon_approved'"
NEW_MAIL = "status = 'pending' AND attempts = 0"
AUTH_POLICY = "email_outbox_salon_auth_insert"

# (name, command, role, USING, WITH CHECK)
CODE_POLICIES = (
    ("email_codes_salon_auth_select", "SELECT", "salon_auth", "true", None),
    ("email_codes_salon_auth_insert", "INSERT", "salon_auth", None, "code_hash IS NULL"),
    ("email_codes_salon_auth_update", "UPDATE", "salon_auth", "true", "true"),
    ("email_codes_salon_worker_select", "SELECT", "salon_worker", "used_at IS NULL", None),
    ("email_codes_salon_worker_update", "UPDATE", "salon_worker",
     "used_at IS NULL AND verified_at IS NULL", "used_at IS NULL AND verified_at IS NULL"),
)

ACTIVATE = """
CREATE FUNCTION salon.activate_new_owner(new_membership uuid) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    UPDATE salon.memberships m SET status = 'active', accepted_at = clock_timestamp()
    WHERE m.id = new_membership AND m.role = 'owner' AND m.status = 'invited'
        AND EXISTS (SELECT 1 FROM identity.users u
                    WHERE u.id = m.user_id AND u.status = 'active'
                        AND u.email_verified_at IS NOT NULL);
    RETURN FOUND;
END $$
"""

HAS_TEMPORARY = """
CREATE FUNCTION identity.has_temporary_password(account uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT EXISTS (SELECT 1 FROM identity.credentials c
                   WHERE c.user_id = account AND c.must_change)
$$
"""


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def _outbox(extra: str) -> None:
    _run("ALTER TABLE messaging.email_outbox DROP CONSTRAINT email_outbox_kind")
    _run(
        "ALTER TABLE messaging.email_outbox ADD CONSTRAINT email_outbox_kind"
        f" CHECK (kind IN ({BOOKING}, {ACCOUNT}, {SALON}{extra}))"
    )
    _run(
        f"ALTER POLICY {AUTH_POLICY} ON messaging.email_outbox WITH CHECK ({NEW_MAIL}"
        f" AND kind IN ({ACCOUNT}{extra}))"
    )


def upgrade() -> None:
    _run("""
        CREATE TABLE identity.email_codes (
            id uuid NOT NULL DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL,
            requested_by uuid NOT NULL,
            code_hash bytea,
            expires_at timestamptz,
            attempts smallint NOT NULL DEFAULT 0,
            verified_at timestamptz,
            used_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT email_codes_pkey PRIMARY KEY (id),
            CONSTRAINT email_codes_user_id_fkey FOREIGN KEY (user_id)
                REFERENCES identity.users (id) ON DELETE CASCADE,
            CONSTRAINT email_codes_requested_by_fkey FOREIGN KEY (requested_by)
                REFERENCES identity.users (id) ON DELETE CASCADE,
            CONSTRAINT email_codes_hash_sha256 CHECK (octet_length(code_hash) = 32),
            CONSTRAINT email_codes_hash_expiry
                CHECK ((code_hash IS NULL) = (expires_at IS NULL))
        )
    """)
    _run("CREATE INDEX email_codes_user_id_idx ON identity.email_codes (user_id, requested_by)")
    _run("CREATE INDEX email_codes_requested_by_idx ON identity.email_codes (requested_by)")
    _run("ALTER TABLE identity.email_codes ENABLE ROW LEVEL SECURITY")
    _run("ALTER TABLE identity.email_codes FORCE ROW LEVEL SECURITY")
    for name, command, role, using, check in CODE_POLICIES:
        statement = f"CREATE POLICY {name} ON identity.email_codes FOR {command} TO {role}"
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    _run("GRANT SELECT, INSERT ON identity.email_codes TO salon_auth")
    _run(
        "GRANT UPDATE (attempts, verified_at, used_at) ON identity.email_codes TO salon_auth"
    )
    _run("GRANT SELECT ON identity.email_codes TO salon_worker")
    _run("GRANT UPDATE (code_hash, expires_at) ON identity.email_codes TO salon_worker")

    _run(
        "ALTER TABLE identity.credentials"
        " ADD COLUMN must_change boolean NOT NULL DEFAULT false,"
        " ADD COLUMN temporary_expires_at timestamptz,"
        " ADD CONSTRAINT credentials_temporary"
        " CHECK (temporary_expires_at IS NULL OR must_change)"
    )
    _run(
        "GRANT UPDATE (must_change, temporary_expires_at) ON identity.credentials"
        " TO salon_auth, salon_operator"
    )

    _outbox(", 'owner_email_code'")

    _run(
        "CREATE POLICY credentials_salon_owner_select ON identity.credentials"
        " FOR SELECT TO salon_owner USING (must_change)"
    )
    _run(ACTIVATE)
    _run("REVOKE EXECUTE ON FUNCTION salon.activate_new_owner(uuid) FROM PUBLIC")
    _run("GRANT EXECUTE ON FUNCTION salon.activate_new_owner(uuid) TO salon_auth")
    _run(HAS_TEMPORARY)
    _run("REVOKE EXECUTE ON FUNCTION identity.has_temporary_password(uuid) FROM PUBLIC")
    _run("GRANT EXECUTE ON FUNCTION identity.has_temporary_password(uuid) TO salon_platform")


def downgrade() -> None:
    _run("DROP FUNCTION identity.has_temporary_password(uuid)")
    _run("DROP FUNCTION salon.activate_new_owner(uuid)")
    _run("DROP POLICY credentials_salon_owner_select ON identity.credentials")
    _run("DELETE FROM messaging.email_outbox WHERE kind = 'owner_email_code'")
    _outbox("")
    _run(
        "ALTER TABLE identity.credentials DROP CONSTRAINT credentials_temporary,"
        " DROP COLUMN temporary_expires_at, DROP COLUMN must_change"
    )
    _run("DROP TABLE identity.email_codes")
