"""Booking: holds, appointments, items, stylist claims, constraints and triggers.

`stylist_claims` is the single list of occupied stylist time (design 4.1): holds and
appointments stay separate, but each must own exactly one claim, enforced by `num_nonnulls`
and the single GiST exclusion `(stylist_id WITH =, during WITH &&, booking_key WITH <>)`.
`appointments` additionally carries its own, independent exclusion as a second guard.

Two deferred constraint triggers keep a confirmed appointment and its claim in sync at commit
time, in either direction: one on `appointments` (a newly confirmed row must have a matching
claim by commit), one on `stylist_claims` (removing or detaching the claim that backs a still
confirmed appointment is rejected at commit). Both run `SECURITY INVOKER`: by the time either
fires, the booking transaction has already set `app.tenant_id` to the row's own tenant, so the
caller's existing tenant-scoped SELECT policy on the other table already makes the matching
row visible; no table owner trick is needed.

`btree_gist` and `postgis` are installed by bootstrap, not here (design 8).

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

# appointments before holds: holds has an optional FK to appointments (appointment_id,
# reschedule_id), never the reverse.
TABLES = (
    """
    CREATE TABLE booking.appointments (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        customer_id uuid NOT NULL,
        branch_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        starts_at timestamptz NOT NULL,
        ends_at timestamptz NOT NULL,
        total numeric(10,2) NOT NULL,
        status text NOT NULL DEFAULT 'confirmed',
        cancelled_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT appointments_pkey PRIMARY KEY (id),
        CONSTRAINT appointments_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT appointments_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT appointments_branch_id_fkey FOREIGN KEY (tenant_id, branch_id)
            REFERENCES salon.branches (tenant_id, id),
        CONSTRAINT appointments_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT appointments_customer_id_fkey FOREIGN KEY (customer_id)
            REFERENCES identity.users (id),
        CONSTRAINT appointments_status CHECK (
            status IN ('confirmed', 'completed', 'cancelled', 'no_show')),
        CONSTRAINT appointments_period CHECK (ends_at > starts_at),
        CONSTRAINT appointments_total CHECK (total >= 0),
        CONSTRAINT appointments_cancelled_at CHECK (
            (status = 'cancelled') = (cancelled_at IS NOT NULL)),
        CONSTRAINT appointments_no_overlap_excl EXCLUDE USING gist (
            stylist_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&)
            WHERE (status <> 'cancelled')
    )
    """,
    "CREATE INDEX appointments_customer_id_starts_at_idx"
    " ON booking.appointments (customer_id, starts_at DESC)",
    "CREATE INDEX appointments_tenant_id_starts_at_idx"
    " ON booking.appointments (tenant_id, starts_at)",
    "CREATE INDEX appointments_tenant_stylist_starts_at_idx"
    " ON booking.appointments (tenant_id, stylist_id, starts_at)",
    """
    CREATE TABLE booking.appointment_items (
        tenant_id uuid NOT NULL,
        appointment_id uuid NOT NULL,
        service_id uuid NOT NULL,
        service_name text NOT NULL,
        price numeric(10,2) NOT NULL,
        duration_minutes integer NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT appointment_items_pkey PRIMARY KEY (tenant_id, appointment_id, service_id),
        CONSTRAINT appointment_items_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT appointment_items_appointment_id_fkey FOREIGN KEY (tenant_id, appointment_id)
            REFERENCES booking.appointments (tenant_id, id),
        CONSTRAINT appointment_items_service_id_fkey FOREIGN KEY (tenant_id, service_id)
            REFERENCES salon.services (tenant_id, id),
        CONSTRAINT appointment_items_price CHECK (price >= 0),
        CONSTRAINT appointment_items_duration CHECK (duration_minutes BETWEEN 1 AND 1440)
    )
    """,
    "CREATE INDEX appointment_items_service_id_idx"
    " ON booking.appointment_items (tenant_id, service_id)",
    """
    CREATE TABLE booking.holds (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        customer_id uuid NOT NULL,
        branch_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        starts_at timestamptz NOT NULL,
        ends_at timestamptz NOT NULL,
        expires_at timestamptz NOT NULL,
        total numeric(10,2) NOT NULL,
        status text NOT NULL DEFAULT 'active',
        request_id uuid NOT NULL,
        request_hash text NOT NULL,
        confirm_request_id uuid,
        reschedule_id uuid,
        appointment_id uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT holds_pkey PRIMARY KEY (id),
        CONSTRAINT holds_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT holds_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES salon.tenants (id),
        CONSTRAINT holds_branch_id_fkey FOREIGN KEY (tenant_id, branch_id)
            REFERENCES salon.branches (tenant_id, id),
        CONSTRAINT holds_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT holds_customer_id_fkey FOREIGN KEY (customer_id)
            REFERENCES identity.users (id),
        CONSTRAINT holds_appointment_id_fkey FOREIGN KEY (tenant_id, appointment_id)
            REFERENCES booking.appointments (tenant_id, id),
        CONSTRAINT holds_reschedule_id_fkey FOREIGN KEY (tenant_id, reschedule_id)
            REFERENCES booking.appointments (tenant_id, id),
        CONSTRAINT holds_status CHECK (status IN ('active', 'confirmed', 'released')),
        CONSTRAINT holds_period CHECK (ends_at > starts_at),
        CONSTRAINT holds_total CHECK (total >= 0),
        CONSTRAINT holds_customer_request_key UNIQUE (customer_id, request_id),
        CONSTRAINT holds_customer_confirm_request_key UNIQUE (customer_id, confirm_request_id)
    )
    """,
    "CREATE UNIQUE INDEX holds_one_active_per_customer_key ON booking.holds (customer_id)"
    " WHERE status = 'active'",
    """
    CREATE TABLE booking.hold_items (
        tenant_id uuid NOT NULL,
        hold_id uuid NOT NULL,
        service_id uuid NOT NULL,
        service_name text NOT NULL,
        price numeric(10,2) NOT NULL,
        duration_minutes integer NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT hold_items_pkey PRIMARY KEY (tenant_id, hold_id, service_id),
        CONSTRAINT hold_items_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT hold_items_hold_id_fkey FOREIGN KEY (tenant_id, hold_id)
            REFERENCES booking.holds (tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT hold_items_service_id_fkey FOREIGN KEY (tenant_id, service_id)
            REFERENCES salon.services (tenant_id, id),
        CONSTRAINT hold_items_price CHECK (price >= 0),
        CONSTRAINT hold_items_duration CHECK (duration_minutes BETWEEN 1 AND 1440)
    )
    """,
    "CREATE INDEX hold_items_service_id_idx ON booking.hold_items (tenant_id, service_id)",
    """
    CREATE TABLE booking.stylist_claims (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        during tstzrange NOT NULL,
        booking_key uuid NOT NULL,
        hold_id uuid,
        appointment_id uuid,
        expires_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT stylist_claims_pkey PRIMARY KEY (id),
        CONSTRAINT stylist_claims_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT stylist_claims_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT stylist_claims_hold_id_fkey FOREIGN KEY (tenant_id, hold_id)
            REFERENCES booking.holds (tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT stylist_claims_appointment_id_fkey FOREIGN KEY (tenant_id, appointment_id)
            REFERENCES booking.appointments (tenant_id, id),
        CONSTRAINT stylist_claims_during_bounds CHECK (
            NOT isempty(during) AND lower_inc(during) AND NOT upper_inc(during)
            AND NOT lower_inf(during) AND NOT upper_inf(during)),
        CONSTRAINT stylist_claims_one_owner CHECK (num_nonnulls(hold_id, appointment_id) = 1),
        CONSTRAINT stylist_claims_expiry_with_hold CHECK (
            (hold_id IS NULL) = (expires_at IS NULL)),
        CONSTRAINT stylist_claims_appointment_id_key UNIQUE (appointment_id),
        CONSTRAINT stylist_claims_no_overlap_excl EXCLUDE USING gist (
            stylist_id WITH =, during WITH &&, booking_key WITH <>)
    )
    """,
    # Partial: only a hold-owned claim's key must be unique; an appointment carries its claim
    # for life once converted, so its (stale) booking_key need not stay unique after that.
    "CREATE UNIQUE INDEX stylist_claims_booking_key_key ON booking.stylist_claims (booking_key)"
    " WHERE hold_id IS NOT NULL",
    "CREATE INDEX stylist_claims_expires_at_idx ON booking.stylist_claims (expires_at)"
    " WHERE expires_at IS NOT NULL",
)

NEW_TABLES = (
    "booking.appointments",
    "booking.appointment_items",
    "booking.holds",
    "booking.hold_items",
    "booking.stylist_claims",
)
UPDATED_AT = ("booking.appointments", "booking.holds")

_APPOINTMENT_STATUS_TRANSITION = """
CREATE FUNCTION booking.check_appointment_status_transition() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status <> 'confirmed' THEN
        RAISE EXCEPTION 'appointment % cannot move from % to %', OLD.id, OLD.status, NEW.status
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$
"""

# Deferred so the delete-then-recreate dance inside one hold/claim/appointment transaction
# (reschedule, confirm) is only checked once the whole transaction's writes have landed.
_APPOINTMENT_HAS_CLAIM = """
CREATE FUNCTION booking.check_appointment_has_claim() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = 'confirmed' AND NOT EXISTS (
        SELECT 1 FROM booking.stylist_claims c
        WHERE c.tenant_id = NEW.tenant_id AND c.appointment_id = NEW.id
          AND c.stylist_id = NEW.stylist_id
          AND c.during = tstzrange(NEW.starts_at, NEW.ends_at, '[)')
    ) THEN
        RAISE EXCEPTION 'confirmed appointment % has no matching stylist claim', NEW.id
            USING ERRCODE = '23503';
    END IF;
    RETURN NULL;
END $$
"""

_CLAIM_STILL_BACKS_APPOINTMENT = """
CREATE FUNCTION booking.check_claim_still_backs_appointment() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    appt RECORD;
BEGIN
    IF OLD.appointment_id IS NULL THEN
        RETURN NULL;
    END IF;
    SELECT a.id, a.stylist_id, a.starts_at, a.ends_at INTO appt
    FROM booking.appointments a
    WHERE a.tenant_id = OLD.tenant_id AND a.id = OLD.appointment_id AND a.status = 'confirmed';
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM booking.stylist_claims c
        WHERE c.tenant_id = OLD.tenant_id AND c.appointment_id = appt.id
          AND c.stylist_id = appt.stylist_id
          AND c.during = tstzrange(appt.starts_at, appt.ends_at, '[)')
    ) THEN
        RAISE EXCEPTION 'confirmed appointment % lost its matching stylist claim', appt.id
            USING ERRCODE = '23503';
    END IF;
    RETURN NULL;
END $$
"""

FUNCTIONS = (
    ("check_appointment_status_transition", _APPOINTMENT_STATUS_TRANSITION),
    ("check_appointment_has_claim", _APPOINTMENT_HAS_CLAIM),
    ("check_claim_still_backs_appointment", _CLAIM_STILL_BACKS_APPOINTMENT),
)

TRIGGERS = (
    "CREATE TRIGGER check_status_transition BEFORE UPDATE ON booking.appointments"
    " FOR EACH ROW WHEN (NEW.status IS DISTINCT FROM OLD.status)"
    " EXECUTE FUNCTION booking.check_appointment_status_transition()",
    "CREATE CONSTRAINT TRIGGER appointment_claim_sync AFTER INSERT OR UPDATE"
    " ON booking.appointments DEFERRABLE INITIALLY DEFERRED"
    " FOR EACH ROW EXECUTE FUNCTION booking.check_appointment_has_claim()",
    "CREATE CONSTRAINT TRIGGER claim_still_backs_appointment AFTER DELETE OR UPDATE"
    " ON booking.stylist_claims DEFERRABLE INITIALLY DEFERRED"
    " FOR EACH ROW EXECUTE FUNCTION booking.check_claim_still_backs_appointment()",
)

OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_CUSTOMER = "customer_id = app.current_user_id()"
OWN_STYLIST_TENANT = f"{OWN_TENANT} AND stylist_id = app.current_stylist_id()"


def _own_items(child_table: str, parent_table: str, parent_fk: str) -> str:
    """Items tables carry no customer_id of their own; ownership is via the parent row."""
    return (
        f"EXISTS (SELECT 1 FROM booking.{parent_table} p WHERE p.tenant_id = {child_table}.tenant_id"
        f" AND p.id = {child_table}.{parent_fk} AND p.customer_id = app.current_user_id())"
    )


def _own_claim() -> str:
    return (
        "(EXISTS (SELECT 1 FROM booking.holds h WHERE h.tenant_id = stylist_claims.tenant_id"
        " AND h.id = stylist_claims.hold_id AND h.customer_id = app.current_user_id())"
        " OR EXISTS (SELECT 1 FROM booking.appointments a"
        " WHERE a.tenant_id = stylist_claims.tenant_id"
        " AND a.id = stylist_claims.appointment_id AND a.customer_id = app.current_user_id()))"
    )


_CLAIM_EXPIRED_OR_OWN = f"({OWN_TENANT} AND (expires_at <= clock_timestamp() OR {_own_claim()}))"
_CLAIM_READ = f"({OWN_TENANT} OR {_own_claim()})"

# (table, role, command, USING, WITH CHECK). Commands without a policy are refused.
POLICIES = (
    # appointments
    ("booking.appointments", "salon_customer", "SELECT", OWN_CUSTOMER, None),
    ("booking.appointments", "salon_customer", "INSERT", None, OWN_CUSTOMER),
    ("booking.appointments", "salon_customer", "UPDATE", OWN_CUSTOMER, OWN_CUSTOMER),
    ("booking.appointments", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("booking.appointments", "salon_tenant", "UPDATE", OWN_TENANT, OWN_TENANT),
    ("booking.appointments", "salon_stylist", "SELECT", OWN_STYLIST_TENANT, None),
    ("booking.appointments", "salon_platform", "SELECT", "true", None),
    ("booking.appointments", "salon_worker", "SELECT", OWN_TENANT, None),
    # appointment_items
    ("booking.appointment_items", "salon_customer", "SELECT",
     _own_items("appointment_items", "appointments", "appointment_id"), None),
    ("booking.appointment_items", "salon_customer", "INSERT", None,
     _own_items("appointment_items", "appointments", "appointment_id")),
    ("booking.appointment_items", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("booking.appointment_items", "salon_stylist", "SELECT",
     "EXISTS (SELECT 1 FROM booking.appointments a"
     " WHERE a.tenant_id = appointment_items.tenant_id AND a.id = appointment_items.appointment_id"
     " AND a.stylist_id = app.current_stylist_id())", None),
    ("booking.appointment_items", "salon_platform", "SELECT", "true", None),
    ("booking.appointment_items", "salon_worker", "SELECT", OWN_TENANT, None),
    # holds
    ("booking.holds", "salon_customer", "SELECT", OWN_CUSTOMER, None),
    ("booking.holds", "salon_customer", "INSERT", None, OWN_CUSTOMER),
    ("booking.holds", "salon_customer", "UPDATE", OWN_CUSTOMER, OWN_CUSTOMER),
    ("booking.holds", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("booking.holds", "salon_stylist", "SELECT", OWN_TENANT, None),
    ("booking.holds", "salon_platform", "SELECT", "true", None),
    ("booking.holds", "salon_worker", "SELECT", OWN_TENANT, None),
    ("booking.holds", "salon_worker", "DELETE", OWN_TENANT, None),
    # hold_items
    ("booking.hold_items", "salon_customer", "SELECT",
     _own_items("hold_items", "holds", "hold_id"), None),
    ("booking.hold_items", "salon_customer", "INSERT", None,
     _own_items("hold_items", "holds", "hold_id")),
    ("booking.hold_items", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("booking.hold_items", "salon_stylist", "SELECT", OWN_TENANT, None),
    ("booking.hold_items", "salon_platform", "SELECT", "true", None),
    # stylist_claims
    ("booking.stylist_claims", "salon_customer", "SELECT", _CLAIM_READ, None),
    ("booking.stylist_claims", "salon_customer", "INSERT", None, OWN_TENANT),
    ("booking.stylist_claims", "salon_customer", "UPDATE",
     _CLAIM_EXPIRED_OR_OWN, _CLAIM_EXPIRED_OR_OWN),
    ("booking.stylist_claims", "salon_customer", "DELETE", _CLAIM_EXPIRED_OR_OWN, None),
    ("booking.stylist_claims", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("booking.stylist_claims", "salon_stylist", "SELECT", OWN_STYLIST_TENANT, None),
    ("booking.stylist_claims", "salon_platform", "SELECT", "true", None),
    ("booking.stylist_claims", "salon_worker", "SELECT", OWN_TENANT, None),
    ("booking.stylist_claims", "salon_worker", "DELETE", OWN_TENANT, None),
)

_ALL_READERS = "salon_tenant, salon_stylist, salon_customer, salon_platform, salon_worker"

GRANTS = (
    f"USAGE ON SCHEMA booking TO {_ALL_READERS}",
    f"SELECT ON booking.appointments TO {_ALL_READERS}",
    "INSERT ON booking.appointments TO salon_customer",
    "UPDATE (status, cancelled_at) ON booking.appointments TO salon_customer, salon_tenant",
    f"SELECT ON booking.appointment_items TO {_ALL_READERS}",
    "INSERT ON booking.appointment_items TO salon_customer",
    f"SELECT ON booking.holds TO {_ALL_READERS}",
    "INSERT ON booking.holds TO salon_customer",
    "UPDATE (status, confirm_request_id, reschedule_id, appointment_id) ON booking.holds"
    " TO salon_customer",
    "DELETE ON booking.holds TO salon_worker",
    "SELECT ON booking.hold_items TO salon_tenant, salon_stylist, salon_customer,"
    " salon_platform",
    "INSERT ON booking.hold_items TO salon_customer",
    f"SELECT ON booking.stylist_claims TO {_ALL_READERS}",
    "INSERT ON booking.stylist_claims TO salon_customer",
    "UPDATE (hold_id, appointment_id, booking_key, during, expires_at) ON booking.stylist_claims"
    " TO salon_customer",
    "DELETE ON booking.stylist_claims TO salon_customer, salon_worker",
)

# Only policies whose USING/CHECK reads a *different* booking table; those must be dropped
# before any table, so that dropping one in FK order never fails on a policy elsewhere that
# still mentions it (DI-1 round trip).
_CROSS_TABLE_POLICY_NAMES = (
    ("booking.appointment_items", "salon_customer", "select"),
    ("booking.appointment_items", "salon_customer", "insert"),
    ("booking.appointment_items", "salon_stylist", "select"),
    ("booking.hold_items", "salon_customer", "select"),
    ("booking.hold_items", "salon_customer", "insert"),
    ("booking.stylist_claims", "salon_customer", "select"),
    ("booking.stylist_claims", "salon_customer", "update"),
    ("booking.stylist_claims", "salon_customer", "delete"),
)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for statement in TABLES:
        _run(statement)
    for table in UPDATED_AT:
        _run(
            f"CREATE TRIGGER set_updated_at BEFORE UPDATE ON {table}"
            " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
        )
    for _name, body in FUNCTIONS:
        _run(body)
    for statement in TRIGGERS:
        _run(statement)
    for table in NEW_TABLES:
        _run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    for table, role, command, using, check in POLICIES:
        statement = f"CREATE POLICY {table.split('.')[1]}_{role}_{command.lower()} ON {table}" \
            f" FOR {command} TO {role}"
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    for grant in GRANTS:
        _run(f"GRANT {grant}")


def downgrade() -> None:
    for table, role, command in _CROSS_TABLE_POLICY_NAMES:
        _run(f"DROP POLICY {table.split('.')[1]}_{role}_{command} ON {table}")
    for table in reversed(NEW_TABLES):
        _run(f"DROP TABLE {table}")
    for name, _body in reversed(FUNCTIONS):
        _run(f"DROP FUNCTION booking.{name}()")
