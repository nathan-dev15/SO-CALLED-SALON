"""Identity tables, audit events and the email outbox, with row security and grants.

Not possible yet, because the tables come later:
  0003  foreign keys for tenant_id and membership_id; owner policies on identity.users;
        worker reads of tenants and branches; the Super Admin membership trigger
  0005  foreign key for appointment_id; stylist policy on identity.users; worker reads of
        appointments; the Super Admin hold and appointment triggers

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

ROLE_VALUES = "'CUSTOMER', 'TENANT_ADMIN', 'STYLIST', 'SUPER_ADMIN'"
BOOKING_KINDS = "'booking_confirmed', 'booking_rescheduled', 'booking_cancelled'"
LINK_KINDS = "'invitation', 'email_verification', 'password_reset'"
ACCOUNT_KINDS = f"{LINK_KINDS}, 'account_exists'"

TABLES = (
    """
    CREATE TABLE identity.users (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        email text,
        name text NOT NULL,
        phone text NOT NULL DEFAULT '',
        status text NOT NULL,
        email_verified_at timestamptz,
        anonymised_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT users_pkey PRIMARY KEY (id),
        CONSTRAINT users_name_length CHECK (char_length(name) BETWEEN 1 AND 120),
        CONSTRAINT users_phone_length CHECK (char_length(phone) <= 30),
        CONSTRAINT users_email_present CHECK (
            CASE WHEN email IS NULL THEN status = 'anonymised' ELSE email <> '' END),
        CONSTRAINT users_status CHECK (
            status IN ('invited', 'active', 'disabled', 'anonymised')),
        CONSTRAINT users_anonymised CHECK (
            (status = 'anonymised') = (anonymised_at IS NOT NULL)
            AND (status <> 'anonymised' OR (email IS NULL AND phone = '')))
    )
    """,
    "CREATE UNIQUE INDEX users_email_key ON identity.users (lower(email))",
    """
    CREATE TABLE identity.credentials (
        user_id uuid NOT NULL,
        password_hash text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT credentials_pkey PRIMARY KEY (user_id),
        CONSTRAINT credentials_user_id_fkey FOREIGN KEY (user_id)
            REFERENCES identity.users (id) ON DELETE CASCADE,
        CONSTRAINT credentials_argon2id CHECK (password_hash LIKE '$argon2id$%')
    )
    """,
    """
    CREATE TABLE identity.platform_admins (
        user_id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT platform_admins_pkey PRIMARY KEY (user_id),
        CONSTRAINT platform_admins_user_id_fkey FOREIGN KEY (user_id)
            REFERENCES identity.users (id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE identity.mfa_factors (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        user_id uuid NOT NULL,
        secret_encrypted bytea NOT NULL,
        confirmed_at timestamptz,
        last_used_step bigint,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT mfa_factors_pkey PRIMARY KEY (id),
        CONSTRAINT mfa_factors_user_id_key UNIQUE (user_id),
        CONSTRAINT mfa_factors_user_id_fkey FOREIGN KEY (user_id)
            REFERENCES identity.users (id) ON DELETE CASCADE
    )
    """,
    f"""
    CREATE TABLE identity.sessions (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        token_hash bytea NOT NULL,
        user_id uuid NOT NULL,
        role text NOT NULL,
        audience text NOT NULL,
        membership_id uuid,
        tenant_id uuid,
        mfa_verified boolean NOT NULL DEFAULT false,
        expires_at timestamptz NOT NULL,
        last_seen_at timestamptz,
        revoked_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT sessions_pkey PRIMARY KEY (id),
        CONSTRAINT sessions_token_hash_key UNIQUE (token_hash),
        CONSTRAINT sessions_user_id_fkey FOREIGN KEY (user_id)
            REFERENCES identity.users (id) ON DELETE CASCADE,
        CONSTRAINT sessions_token_hash_sha256 CHECK (octet_length(token_hash) = 32),
        CONSTRAINT sessions_role CHECK (role IN ({ROLE_VALUES})),
        CONSTRAINT sessions_audience CHECK (audience IN ('app', 'admin')),
        CONSTRAINT sessions_admin_audience CHECK (
            (role = 'SUPER_ADMIN') = (audience = 'admin')),
        CONSTRAINT sessions_admin_mfa CHECK (audience <> 'admin' OR mfa_verified),
        CONSTRAINT sessions_staff_scope CHECK (
            (role IN ('TENANT_ADMIN', 'STYLIST')) = (membership_id IS NOT NULL)
            AND (membership_id IS NULL) = (tenant_id IS NULL))
    )
    """,
    "CREATE INDEX sessions_user_id_created_at_idx ON identity.sessions (user_id, created_at)",
    "CREATE INDEX sessions_membership_id_idx ON identity.sessions (membership_id)",
    "CREATE INDEX sessions_expires_at_idx ON identity.sessions (expires_at)",
    f"""
    CREATE TABLE identity.one_time_tokens (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        user_id uuid NOT NULL,
        kind text NOT NULL,
        membership_id uuid,
        token_hash bytea,
        expires_at timestamptz,
        used_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT one_time_tokens_pkey PRIMARY KEY (id),
        CONSTRAINT one_time_tokens_token_hash_key UNIQUE (token_hash),
        CONSTRAINT one_time_tokens_user_id_fkey FOREIGN KEY (user_id)
            REFERENCES identity.users (id) ON DELETE CASCADE,
        CONSTRAINT one_time_tokens_kind CHECK (kind IN ({LINK_KINDS})),
        CONSTRAINT one_time_tokens_membership CHECK (
            (kind = 'invitation') = (membership_id IS NOT NULL)),
        CONSTRAINT one_time_tokens_hash_sha256 CHECK (octet_length(token_hash) = 32),
        CONSTRAINT one_time_tokens_hash_expiry CHECK (
            (token_hash IS NULL) = (expires_at IS NULL))
    )
    """,
    """
    CREATE UNIQUE INDEX one_time_tokens_unused_key
        ON identity.one_time_tokens (user_id, kind, membership_id)
        NULLS NOT DISTINCT WHERE used_at IS NULL
    """,
    "CREATE INDEX one_time_tokens_user_id_idx ON identity.one_time_tokens (user_id)",
    "CREATE INDEX one_time_tokens_expires_at_idx ON identity.one_time_tokens (expires_at)",
    """
    CREATE TABLE identity.rate_limits (
        key_hash bytea NOT NULL,
        window_start timestamptz NOT NULL,
        count integer NOT NULL,
        expires_at timestamptz NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT rate_limits_pkey PRIMARY KEY (key_hash, window_start),
        CONSTRAINT rate_limits_count CHECK (count >= 0)
    )
    """,
    "CREATE INDEX rate_limits_expires_at_idx ON identity.rate_limits (expires_at)",
    f"""
    CREATE TABLE audit.events (
        id bigint GENERATED ALWAYS AS IDENTITY,
        occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        tenant_id uuid,
        actor_user_id uuid,
        actor_role text,
        action text NOT NULL,
        entity_type text NOT NULL,
        entity_id uuid,
        changes jsonb NOT NULL DEFAULT '{{}}'::jsonb,
        request_id text,
        source_ip inet,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT events_pkey PRIMARY KEY (id),
        CONSTRAINT events_actor_role CHECK (actor_role IN ({ROLE_VALUES})),
        CONSTRAINT events_action_length CHECK (char_length(action) BETWEEN 1 AND 80),
        CONSTRAINT events_entity_type_length CHECK (char_length(entity_type) BETWEEN 1 AND 80),
        CONSTRAINT events_changes_object CHECK (jsonb_typeof(changes) = 'object'),
        CONSTRAINT events_request_id_length CHECK (char_length(request_id) <= 64)
    )
    """,
    "CREATE INDEX events_tenant_id_occurred_at_idx ON audit.events (tenant_id, occurred_at DESC)",
    "CREATE INDEX events_entity_idx ON audit.events (entity_type, entity_id)",
    "CREATE INDEX events_occurred_at_brin ON audit.events USING brin (occurred_at)",
    f"""
    CREATE TABLE messaging.email_outbox (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid,
        user_id uuid NOT NULL,
        appointment_id uuid,
        token_id uuid,
        kind text NOT NULL,
        event_id uuid NOT NULL,
        snapshot jsonb NOT NULL DEFAULT '{{}}'::jsonb,
        status text NOT NULL DEFAULT 'pending',
        attempts smallint NOT NULL DEFAULT 0,
        next_attempt_at timestamptz NOT NULL DEFAULT now(),
        sent_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT email_outbox_pkey PRIMARY KEY (id),
        CONSTRAINT email_outbox_event_key UNIQUE (kind, event_id),
        CONSTRAINT email_outbox_user_id_fkey FOREIGN KEY (user_id)
            REFERENCES identity.users (id) ON DELETE CASCADE,
        CONSTRAINT email_outbox_token_id_fkey FOREIGN KEY (token_id)
            REFERENCES identity.one_time_tokens (id) ON DELETE CASCADE,
        CONSTRAINT email_outbox_kind CHECK (kind IN ({BOOKING_KINDS}, {ACCOUNT_KINDS})),
        CONSTRAINT email_outbox_appointment CHECK (
            (kind IN ({BOOKING_KINDS})) = (appointment_id IS NOT NULL)),
        CONSTRAINT email_outbox_booking_tenant CHECK (
            kind NOT IN ({BOOKING_KINDS}) OR tenant_id IS NOT NULL),
        CONSTRAINT email_outbox_token CHECK (
            (kind IN ({LINK_KINDS})) = (token_id IS NOT NULL)),
        -- Only non-personal booking values; booking emails carry all of them, others none.
        CONSTRAINT email_outbox_snapshot CHECK (
            jsonb_typeof(snapshot) = 'object'
            AND CASE WHEN kind IN ({BOOKING_KINDS})
                THEN snapshot ?& ARRAY['starts_at', 'ends_at', 'services', 'total']
                     AND snapshot - ARRAY['starts_at', 'ends_at', 'previous_starts_at',
                                          'services', 'total'] = '{{}}'::jsonb
                ELSE snapshot = '{{}}'::jsonb END),
        CONSTRAINT email_outbox_status CHECK (
            status IN ('pending', 'sent', 'failed', 'skipped')),
        CONSTRAINT email_outbox_attempts CHECK (attempts BETWEEN 0 AND 5),
        CONSTRAINT email_outbox_sent CHECK ((status = 'sent') = (sent_at IS NOT NULL))
    )
    """,
    "CREATE UNIQUE INDEX email_outbox_token_id_key ON messaging.email_outbox (token_id)"
    " WHERE token_id IS NOT NULL",
    "CREATE INDEX email_outbox_user_id_idx ON messaging.email_outbox (user_id)",
    "CREATE INDEX email_outbox_appointment_id_idx ON messaging.email_outbox (appointment_id)",
    "CREATE INDEX email_outbox_due_idx ON messaging.email_outbox (next_attempt_at)"
    " WHERE status = 'pending'",
)

# (table, role, command, USING, WITH CHECK). Commands without a policy are refused.
SELF_ID = "id = app.current_user_id()"
OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_ACTOR = f"{OWN_TENANT} AND actor_user_id = app.current_user_id()"
NEW_MAIL = "status = 'pending' AND attempts = 0"
PENDING_RECIPIENT = (
    "EXISTS (SELECT 1 FROM messaging.email_outbox o WHERE o.user_id = users.id"
    " AND o.status = 'pending' AND o.tenant_id IS NOT DISTINCT FROM app.current_tenant_id())"
)
PENDING_TOKEN = (
    "EXISTS (SELECT 1 FROM messaging.email_outbox o"
    " WHERE o.token_id = one_time_tokens.id AND o.status = 'pending')"
)
UNUSED_PENDING_TOKEN = f"used_at IS NULL AND {PENDING_TOKEN}"
EXPIRED = "expires_at <= clock_timestamp()"

POLICIES = (
    ("identity.users", "salon_auth", "SELECT", "true", None),
    ("identity.users", "salon_auth", "INSERT", None, "status <> 'anonymised'"),
    ("identity.users", "salon_auth", "UPDATE", "status <> 'anonymised'", "status <> 'anonymised'"),
    ("identity.users", "salon_customer", "SELECT", SELF_ID, None),
    ("identity.users", "salon_customer", "UPDATE", SELF_ID, SELF_ID),
    ("identity.users", "salon_tenant", "SELECT", SELF_ID, None),
    ("identity.users", "salon_stylist", "SELECT", SELF_ID, None),
    ("identity.users", "salon_platform", "SELECT", "true", None),
    ("identity.users", "salon_worker", "SELECT", PENDING_RECIPIENT, None),
    ("identity.users", "salon_operator", "ALL", "true", "true"),
    ("identity.credentials", "salon_auth", "ALL", "true", "true"),
    ("identity.credentials", "salon_operator", "ALL", "true", "true"),
    ("identity.platform_admins", "salon_platform", "SELECT", "true", None),
    ("identity.platform_admins", "salon_operator", "ALL", "true", "true"),
    ("identity.mfa_factors", "salon_platform", "SELECT", "true", None),
    ("identity.mfa_factors", "salon_platform", "UPDATE", "true", "true"),
    ("identity.mfa_factors", "salon_operator", "ALL", "true", "true"),
    ("identity.sessions", "salon_auth", "SELECT", "true", None),
    ("identity.sessions", "salon_auth", "INSERT", None, "audience = 'app'"),
    ("identity.sessions", "salon_auth", "UPDATE", "true", "true"),
    ("identity.sessions", "salon_platform", "SELECT", "true", None),
    ("identity.sessions", "salon_platform", "INSERT", None, "audience = 'admin'"),
    ("identity.sessions", "salon_platform", "UPDATE", "audience = 'admin'", "audience = 'admin'"),
    ("identity.sessions", "salon_worker", "SELECT", EXPIRED, None),
    ("identity.sessions", "salon_worker", "DELETE", EXPIRED, None),
    ("identity.sessions", "salon_operator", "ALL", "true", "true"),
    ("identity.one_time_tokens", "salon_auth", "SELECT", "true", None),
    ("identity.one_time_tokens", "salon_auth", "INSERT", None, "token_hash IS NULL"),
    ("identity.one_time_tokens", "salon_auth", "UPDATE", "true", "true"),
    ("identity.one_time_tokens", "salon_auth", "DELETE", "true", None),
    ("identity.one_time_tokens", "salon_worker", "SELECT", f"{EXPIRED} OR {PENDING_TOKEN}", None),
    ("identity.one_time_tokens", "salon_worker", "UPDATE",
     UNUSED_PENDING_TOKEN, UNUSED_PENDING_TOKEN),
    ("identity.one_time_tokens", "salon_worker", "DELETE", EXPIRED, None),
    ("identity.one_time_tokens", "salon_operator", "ALL", "true", "true"),
    ("audit.events", "salon_auth", "INSERT", None, "true"),
    ("audit.events", "salon_tenant", "INSERT", None, OWN_ACTOR),
    ("audit.events", "salon_stylist", "INSERT", None, OWN_ACTOR),
    ("audit.events", "salon_customer", "INSERT", None,
     "actor_user_id = app.current_user_id() AND actor_role = 'CUSTOMER'"
     f" AND (tenant_id IS NULL OR {OWN_TENANT})"),
    ("audit.events", "salon_platform", "INSERT", None, "true"),
    ("audit.events", "salon_platform", "SELECT", "true", None),
    ("audit.events", "salon_operator", "INSERT", None, "true"),
    ("messaging.email_outbox", "salon_auth", "INSERT", None,
     f"{NEW_MAIL} AND kind IN ({ACCOUNT_KINDS})"),
    ("messaging.email_outbox", "salon_tenant", "INSERT", None, f"{NEW_MAIL} AND {OWN_TENANT}"),
    ("messaging.email_outbox", "salon_customer", "INSERT", None,
     f"{NEW_MAIL} AND {OWN_TENANT} AND user_id = app.current_user_id()"
     f" AND kind IN ({BOOKING_KINDS})"),
    ("messaging.email_outbox", "salon_platform", "INSERT", None,
     f"{NEW_MAIL} AND kind = 'invitation'"),
    ("messaging.email_outbox", "salon_worker", "SELECT", "true", None),
    ("messaging.email_outbox", "salon_worker", "UPDATE", "true", "true"),
)

ALL_GRANTEES = (
    "salon_auth, salon_tenant, salon_stylist, salon_customer, salon_platform,"
    " salon_ratelimit, salon_worker, salon_operator"
)

GRANTS = (
    "USAGE ON SCHEMA identity TO " + ALL_GRANTEES,
    "USAGE ON SCHEMA audit TO salon_auth, salon_tenant, salon_stylist, salon_customer,"
    " salon_platform, salon_operator",
    "USAGE ON SCHEMA messaging TO salon_auth, salon_tenant, salon_customer, salon_platform,"
    " salon_worker",
    # users
    "SELECT ON identity.users TO salon_auth, salon_tenant, salon_stylist, salon_customer,"
    " salon_platform",
    "INSERT ON identity.users TO salon_auth",
    "UPDATE (email, name, phone, status, email_verified_at) ON identity.users TO salon_auth",
    "UPDATE (name, phone) ON identity.users TO salon_customer",
    "SELECT (id, email, name, status) ON identity.users TO salon_worker",
    "SELECT, INSERT, UPDATE ON identity.users TO salon_operator",
    # credentials: readable by the sign-in role only
    "SELECT, INSERT, DELETE ON identity.credentials TO salon_auth",
    "UPDATE (password_hash) ON identity.credentials TO salon_auth",
    "SELECT (user_id), INSERT, DELETE ON identity.credentials TO salon_operator",
    "UPDATE (password_hash) ON identity.credentials TO salon_operator",
    # platform_admins
    "SELECT ON identity.platform_admins TO salon_platform",
    "SELECT, INSERT, DELETE ON identity.platform_admins TO salon_operator",
    # mfa_factors: the admin sign-in records the used TOTP step
    "SELECT ON identity.mfa_factors TO salon_platform",
    "UPDATE (last_used_step) ON identity.mfa_factors TO salon_platform",
    "SELECT (id, user_id), INSERT, DELETE ON identity.mfa_factors TO salon_operator",
    "UPDATE (secret_encrypted, confirmed_at, last_used_step) ON identity.mfa_factors"
    " TO salon_operator",
    # sessions
    "SELECT, INSERT ON identity.sessions TO salon_auth, salon_platform",
    "UPDATE (revoked_at, last_seen_at) ON identity.sessions TO salon_auth, salon_platform",
    "SELECT (id, expires_at), DELETE ON identity.sessions TO salon_worker",
    "SELECT (id, user_id, revoked_at), DELETE ON identity.sessions TO salon_operator",
    "UPDATE (revoked_at) ON identity.sessions TO salon_operator",
    # one_time_tokens
    "SELECT, INSERT, DELETE ON identity.one_time_tokens TO salon_auth",
    "UPDATE (used_at) ON identity.one_time_tokens TO salon_auth",
    "SELECT (id, user_id, kind, membership_id, expires_at, used_at), DELETE"
    " ON identity.one_time_tokens TO salon_worker",
    "UPDATE (token_hash, expires_at) ON identity.one_time_tokens TO salon_worker",
    "SELECT (id, user_id), DELETE ON identity.one_time_tokens TO salon_operator",
    # rate_limits
    "SELECT, INSERT, UPDATE ON identity.rate_limits TO salon_ratelimit",
    "SELECT (key_hash, window_start, expires_at), DELETE ON identity.rate_limits TO salon_worker",
    # audit
    "INSERT ON audit.events TO salon_auth, salon_tenant, salon_stylist, salon_customer,"
    " salon_platform, salon_operator",
    "SELECT ON audit.events TO salon_platform",
    # outbox
    "INSERT ON messaging.email_outbox TO salon_auth, salon_tenant, salon_customer,"
    " salon_platform",
    "SELECT ON messaging.email_outbox TO salon_worker",
    "UPDATE (status, attempts, next_attempt_at, sent_at) ON messaging.email_outbox"
    " TO salon_worker",
)

# The one SECURITY DEFINER function (design 3.3): a yes or no about one account, so that the
# sign-in role can respect Super Admin accounts without reading identity.platform_admins.
# It runs as salon_owner, which forced row security binds too, hence the owner's policy.
IS_PLATFORM_ADMIN = """
CREATE FUNCTION identity.is_platform_admin(account uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT EXISTS (SELECT 1 FROM identity.platform_admins p WHERE p.user_id = account)
$$
"""
NOT_ADMIN_ID = "NOT identity.is_platform_admin(id)"
NOT_ADMIN_USER = "NOT identity.is_platform_admin(user_id)"

# Restrictive: applied on top of every permissive policy, whatever is added later.
# (table, command, USING, WITH CHECK), all for salon_auth.
RESTRICTIONS = (
    ("identity.users", "UPDATE", NOT_ADMIN_ID, NOT_ADMIN_ID),
    ("identity.credentials", "INSERT", None, NOT_ADMIN_USER),
    ("identity.credentials", "UPDATE", NOT_ADMIN_USER, NOT_ADMIN_USER),
    ("identity.credentials", "DELETE", NOT_ADMIN_USER, None),
    ("identity.sessions", "INSERT", None, NOT_ADMIN_USER),
    # Revoking stays possible; a session of a Super Admin account cannot be kept or revived.
    ("identity.sessions", "UPDATE", "true", f"revoked_at IS NOT NULL OR {NOT_ADMIN_USER}"),
    ("identity.one_time_tokens", "INSERT", None, NOT_ADMIN_USER),
)

# In creation order. rate_limits holds keyed hashes and counts only (design 2.1), so it is
# the one table without row security.
SECURED = (
    "identity.users",
    "identity.credentials",
    "identity.platform_admins",
    "identity.mfa_factors",
    "identity.sessions",
    "identity.one_time_tokens",
    "audit.events",
    "messaging.email_outbox",
)

UPDATED_AT = (
    "identity.users",
    "identity.credentials",
    "identity.mfa_factors",
    "identity.rate_limits",
    "messaging.email_outbox",
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for statement in TABLES:
        _run(statement)

    for table in UPDATED_AT:
        _run(
            f"CREATE TRIGGER set_updated_at BEFORE UPDATE ON {table}"
            " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
        )

    _run(
        """
        CREATE FUNCTION audit.reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit events are append only' USING ERRCODE = 'restrict_violation';
        END $$
        """
    )
    _run(
        "CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE ON audit.events"
        " FOR EACH ROW EXECUTE FUNCTION audit.reject_change()"
    )
    _run(
        "CREATE TRIGGER events_no_truncate BEFORE TRUNCATE ON audit.events"
        " FOR EACH STATEMENT EXECUTE FUNCTION audit.reject_change()"
    )

    _run(IS_PLATFORM_ADMIN)
    _run("GRANT EXECUTE ON FUNCTION identity.is_platform_admin(uuid) TO salon_auth")
    _run(
        "CREATE POLICY platform_admins_salon_owner_select ON identity.platform_admins"
        " FOR SELECT TO salon_owner USING (true)"
    )
    # A promoted account starts clean. Runs with the rights of whoever inserts the row.
    _run(
        """
        CREATE FUNCTION identity.revoke_sessions_of_new_admin() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE identity.sessions SET revoked_at = clock_timestamp()
            WHERE user_id = NEW.user_id AND revoked_at IS NULL;
            RETURN NEW;
        END $$
        """
    )
    _run(
        "CREATE TRIGGER platform_admins_revoke_sessions AFTER INSERT ON identity.platform_admins"
        " FOR EACH ROW EXECUTE FUNCTION identity.revoke_sessions_of_new_admin()"
    )

    for table in SECURED:
        _run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    for table, role, command, using, check in POLICIES:
        name = f"{table.split('.')[1]}_{role}_{command.lower()}"
        statement = f"CREATE POLICY {name} ON {table} FOR {command} TO {role}"
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    for table, command, using, check in RESTRICTIONS:
        name = f"{table.split('.')[1]}_not_platform_admin_{command.lower()}"
        statement = f"CREATE POLICY {name} ON {table} AS RESTRICTIVE FOR {command} TO salon_auth"
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    for grant in GRANTS:
        _run(f"GRANT {grant}")


def downgrade() -> None:
    # Policies that read another table go first, or that table cannot be dropped.
    _run("DROP POLICY users_salon_worker_select ON identity.users")
    for command in ("select", "update"):
        _run(f"DROP POLICY one_time_tokens_salon_worker_{command} ON identity.one_time_tokens")
    for table in ("identity.rate_limits", *reversed(SECURED)):
        _run(f"DROP TABLE {table}")  # remaining policies, triggers and grants go with it
    for function in (
        "audit.reject_change()",
        "identity.revoke_sessions_of_new_admin()",
        "identity.is_platform_admin(uuid)",
    ):
        _run(f"DROP FUNCTION {function}")
    for schema in ("identity", "audit", "messaging"):
        _run(f"REVOKE USAGE ON SCHEMA {schema} FROM {ALL_GRANTEES}")
