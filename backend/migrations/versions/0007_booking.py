"""Booking: holds, appointments, items and stylist claims, with row security and grants.

Design 2.3 and 4.1 (docs/DATABASE_DESIGN.md) and docs/sprints/sprint-04/DATABASE_PREP.md.
The constraints are the guarantee against double booking, whatever the application does:

* `stylist_claims` is the one list of occupied stylist time (holds and appointments);
* `appointments` has a second stylist guard and, since decision D-018 rule 1 (G17), a guard
  that one customer cannot hold overlapping appointments, at one salon or two;
* a deferred check rejects a booked appointment without its claim at commit.

Also adds the foreign key that 0002 left out: `email_outbox.appointment_id`. Reads of a
customer's own history at a suspended salon, and the platform admin guard, are 0008.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

TENANT_COLUMN = """
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,"""

TABLES = (
    # appointments first: holds and claims point at them
    f"""
    CREATE TABLE booking.appointments ({TENANT_COLUMN}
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
        CONSTRAINT appointments_customer_id_fkey FOREIGN KEY (customer_id)
            REFERENCES identity.users (id),
        CONSTRAINT appointments_branch_id_fkey FOREIGN KEY (tenant_id, branch_id)
            REFERENCES salon.branches (tenant_id, id),
        CONSTRAINT appointments_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT appointments_range CHECK (ends_at > starts_at),
        CONSTRAINT appointments_total CHECK (total >= 0),
        CONSTRAINT appointments_status CHECK (
            status IN ('confirmed', 'completed', 'cancelled', 'no_show')),
        CONSTRAINT appointments_cancelled CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL)),
        -- Second guard for the stylist, independent of the claims.
        CONSTRAINT appointments_stylist_no_overlap_excl EXCLUDE USING gist (
            stylist_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&)
            WHERE (status <> 'cancelled'),
        -- D-018 rule 1 (G17): one customer, no overlapping bookings, at any salon.
        CONSTRAINT appointments_customer_no_overlap_excl EXCLUDE USING gist (
            customer_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&)
            WHERE (status <> 'cancelled')
    )
    """,
    "CREATE INDEX appointments_customer_id_idx ON booking.appointments"
    " (customer_id, starts_at DESC)",
    "CREATE INDEX appointments_tenant_id_starts_at_idx ON booking.appointments"
    " (tenant_id, starts_at)",
    "CREATE INDEX appointments_stylist_id_idx ON booking.appointments"
    " (tenant_id, stylist_id, starts_at)",
    "CREATE INDEX appointments_branch_id_idx ON booking.appointments (tenant_id, branch_id)",
    f"""
    CREATE TABLE booking.appointment_items (
        tenant_id uuid NOT NULL,
        appointment_id uuid NOT NULL,
        service_id uuid NOT NULL,
        service_name text NOT NULL,
        price numeric(10,2) NOT NULL,
        duration_minutes integer NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT appointment_items_pkey PRIMARY KEY (tenant_id, appointment_id, service_id),
        CONSTRAINT appointment_items_appointment_id_fkey FOREIGN KEY (tenant_id, appointment_id)
            REFERENCES booking.appointments (tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT appointment_items_service_id_fkey FOREIGN KEY (tenant_id, service_id)
            REFERENCES salon.services (tenant_id, id),
        CONSTRAINT appointment_items_price CHECK (price >= 0),
        CONSTRAINT appointment_items_duration CHECK (duration_minutes BETWEEN 1 AND 1440)
    )
    """,
    "CREATE INDEX appointment_items_service_id_idx ON booking.appointment_items"
    " (tenant_id, service_id)",
    f"""
    CREATE TABLE booking.holds ({TENANT_COLUMN}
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
        CONSTRAINT holds_request_key UNIQUE (customer_id, request_id),
        CONSTRAINT holds_confirm_request_key UNIQUE (customer_id, confirm_request_id),
        CONSTRAINT holds_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES salon.tenants (id),
        CONSTRAINT holds_customer_id_fkey FOREIGN KEY (customer_id)
            REFERENCES identity.users (id),
        CONSTRAINT holds_branch_id_fkey FOREIGN KEY (tenant_id, branch_id)
            REFERENCES salon.branches (tenant_id, id),
        CONSTRAINT holds_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT holds_reschedule_id_fkey FOREIGN KEY (tenant_id, reschedule_id)
            REFERENCES booking.appointments (tenant_id, id),
        CONSTRAINT holds_appointment_id_fkey FOREIGN KEY (tenant_id, appointment_id)
            REFERENCES booking.appointments (tenant_id, id),
        CONSTRAINT holds_range CHECK (ends_at > starts_at),
        CONSTRAINT holds_total CHECK (total >= 0),
        CONSTRAINT holds_status CHECK (status IN ('active', 'confirmed', 'released')),
        CONSTRAINT holds_request_hash CHECK (length(request_hash) BETWEEN 1 AND 128),
        CONSTRAINT holds_confirmed CHECK (
            (status = 'confirmed') = (appointment_id IS NOT NULL)
            AND (confirm_request_id IS NULL OR status = 'confirmed'))
    )
    """,
    # One live hold per customer (design 4.3). "Live" is not tested here: an expired active
    # row is released by the next hold.
    "CREATE UNIQUE INDEX holds_one_active_key ON booking.holds (customer_id)"
    " WHERE status = 'active'",
    "CREATE INDEX holds_branch_id_idx ON booking.holds (tenant_id, branch_id)",
    "CREATE INDEX holds_stylist_id_idx ON booking.holds (tenant_id, stylist_id)",
    "CREATE INDEX holds_reschedule_id_idx ON booking.holds (tenant_id, reschedule_id)",
    "CREATE INDEX holds_appointment_id_idx ON booking.holds (tenant_id, appointment_id)",
    "CREATE INDEX holds_expires_at_idx ON booking.holds (expires_at)",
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
        CONSTRAINT hold_items_hold_id_fkey FOREIGN KEY (tenant_id, hold_id)
            REFERENCES booking.holds (tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT hold_items_service_id_fkey FOREIGN KEY (tenant_id, service_id)
            REFERENCES salon.services (tenant_id, id),
        CONSTRAINT hold_items_price CHECK (price >= 0),
        CONSTRAINT hold_items_duration CHECK (duration_minutes BETWEEN 1 AND 1440)
    )
    """,
    "CREATE INDEX hold_items_service_id_idx ON booking.hold_items (tenant_id, service_id)",
    f"""
    CREATE TABLE booking.stylist_claims ({TENANT_COLUMN}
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
        CONSTRAINT stylist_claims_range CHECK (
            NOT isempty(during) AND lower_inc(during) AND NOT upper_inc(during)
            AND NOT lower_inf(during) AND NOT upper_inf(during)),
        CONSTRAINT stylist_claims_owner CHECK (num_nonnulls(hold_id, appointment_id) = 1),
        CONSTRAINT stylist_claims_expiry CHECK ((hold_id IS NULL) = (expires_at IS NULL)),
        CONSTRAINT stylist_claims_key CHECK (appointment_id IS NULL OR booking_key = appointment_id),
        -- Same stylist, overlapping time and a different booking: the one rule for holds
        -- and appointments. A reschedule hold shares its key with the appointment it moves.
        CONSTRAINT stylist_claims_no_overlap_excl EXCLUDE USING gist (
            stylist_id WITH =, during WITH &&, booking_key WITH <>)
    )
    """,
    "CREATE UNIQUE INDEX stylist_claims_hold_key ON booking.stylist_claims (booking_key)"
    " WHERE hold_id IS NOT NULL",
    "CREATE UNIQUE INDEX stylist_claims_appointment_key ON booking.stylist_claims"
    " (appointment_id) WHERE appointment_id IS NOT NULL",
    "CREATE INDEX stylist_claims_hold_id_idx ON booking.stylist_claims (tenant_id, hold_id)",
    "CREATE INDEX stylist_claims_stylist_id_idx ON booking.stylist_claims"
    " (tenant_id, stylist_id)",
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

# The only moves of a status: a booking leaves `confirmed` once, a hold leaves `active` once.
STATUS_TRIGGERS = """
CREATE FUNCTION booking.check_appointment_status() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IS DISTINCT FROM OLD.status AND OLD.status <> 'confirmed' THEN
        RAISE EXCEPTION 'an appointment that is % cannot become %', OLD.status, NEW.status
            USING ERRCODE = 'check_violation', CONSTRAINT = 'appointments_status_transition';
    END IF;
    RETURN NEW;
END $$
""", """
CREATE FUNCTION booking.check_hold_status() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IS DISTINCT FROM OLD.status AND OLD.status <> 'active' THEN
        RAISE EXCEPTION 'a hold that is % cannot become %', OLD.status, NEW.status
            USING ERRCODE = 'check_violation', CONSTRAINT = 'holds_status_transition';
    END IF;
    RETURN NEW;
END $$
"""

# DI-4. Every appointment that is not cancelled owns exactly the claim of its stylist and
# time; a cancelled one owns none. Checked at commit, from both sides, so the order of
# statements inside a transaction (such as a reschedule) does not matter. It runs as
# salon_owner because the caller may not see the claims; salon_owner has its own SELECT
# policy on both tables.
SYNC_FUNCTION = """
CREATE FUNCTION booking.check_appointment_claim() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    target uuid;
    appt record;
    matching integer;
BEGIN
    IF TG_TABLE_NAME = 'appointments' THEN
        IF TG_OP = 'DELETE' THEN RETURN NULL; END IF;
        target := NEW.id;
    ELSE
        target := CASE WHEN TG_OP = 'DELETE' THEN OLD.appointment_id ELSE NEW.appointment_id END;
        IF target IS NULL THEN RETURN NULL; END IF;
    END IF;
    SELECT a.status, a.stylist_id, a.starts_at, a.ends_at INTO appt
    FROM booking.appointments a WHERE a.id = target;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT count(*) INTO matching FROM booking.stylist_claims c
    WHERE c.appointment_id = target AND c.stylist_id = appt.stylist_id
        AND c.during = tstzrange(appt.starts_at, appt.ends_at, '[)');
    IF appt.status = 'cancelled' THEN
        IF EXISTS (SELECT 1 FROM booking.stylist_claims c WHERE c.appointment_id = target) THEN
            RAISE EXCEPTION 'a cancelled appointment still holds stylist time'
                USING ERRCODE = 'check_violation', CONSTRAINT = 'appointments_claim_sync';
        END IF;
    ELSIF matching <> 1 THEN
        RAISE EXCEPTION 'appointment without the matching stylist claim'
            USING ERRCODE = 'check_violation', CONSTRAINT = 'appointments_claim_sync';
    END IF;
    RETURN NULL;
END $$
"""

OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_CUSTOMER = "customer_id = app.current_user_id()"
OWN_STYLIST = f"{OWN_TENANT} AND stylist_id = app.current_stylist_id()"
# The customer's row security on holds and appointments narrows these to the caller's own.
OWN_HOLD = (
    "EXISTS (SELECT 1 FROM booking.holds h WHERE h.tenant_id = {t}.tenant_id"
    " AND h.id = {t}.{c})"
)
OWN_APPOINTMENT = (
    "EXISTS (SELECT 1 FROM booking.appointments a WHERE a.tenant_id = {t}.tenant_id"
    " AND a.id = {t}.{c})"
)
EXPIRED_CLAIM = "expires_at IS NOT NULL AND expires_at <= clock_timestamp()"
OLD_HOLD = "expires_at <= clock_timestamp() - interval '24 hours'"
CLAIM_OWNER = (
    f"(hold_id IS NOT NULL AND {OWN_HOLD.format(t='stylist_claims', c='hold_id')})"
    f" OR (appointment_id IS NOT NULL AND"
    f" {OWN_APPOINTMENT.format(t='stylist_claims', c='appointment_id')})"
)
ITEM_OF_OWN_HOLD = OWN_HOLD.format(t="hold_items", c="hold_id")
ITEM_OF_OWN_APPOINTMENT = OWN_APPOINTMENT.format(t="appointment_items", c="appointment_id")
ITEM_OF_STYLIST_APPOINTMENT = (
    "EXISTS (SELECT 1 FROM booking.appointments a WHERE a.tenant_id = appointment_items.tenant_id"
    " AND a.id = appointment_items.appointment_id AND a.stylist_id = app.current_stylist_id())"
)

# (table, role, command, USING, WITH CHECK). Commands without a policy are refused.
POLICIES = (
    # appointments
    ("appointments", "salon_customer", "SELECT", OWN_CUSTOMER, None),
    ("appointments", "salon_customer", "INSERT", None,
     f"{OWN_CUSTOMER} AND {OWN_TENANT} AND status = 'confirmed'"),
    ("appointments", "salon_customer", "UPDATE", OWN_CUSTOMER,
     f"{OWN_CUSTOMER} AND {OWN_TENANT} AND status IN ('confirmed', 'cancelled')"),
    ("appointments", "salon_tenant", "SELECT", OWN_TENANT, None),
    # The owner marks a visit completed or a no-show; the customer cancels (M6).
    ("appointments", "salon_tenant", "UPDATE", OWN_TENANT,
     f"{OWN_TENANT} AND status IN ('confirmed', 'completed', 'no_show')"),
    ("appointments", "salon_stylist", "SELECT", OWN_STYLIST, None),
    ("appointments", "salon_platform", "SELECT", "true", None),
    ("appointments", "salon_owner", "SELECT", "true", None),
    # appointment_items
    ("appointment_items", "salon_customer", "SELECT", ITEM_OF_OWN_APPOINTMENT, None),
    ("appointment_items", "salon_customer", "INSERT", None,
     f"{OWN_TENANT} AND {ITEM_OF_OWN_APPOINTMENT}"),
    ("appointment_items", "salon_customer", "DELETE", ITEM_OF_OWN_APPOINTMENT, None),
    ("appointment_items", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("appointment_items", "salon_stylist", "SELECT",
     f"{OWN_TENANT} AND {ITEM_OF_STYLIST_APPOINTMENT}", None),
    ("appointment_items", "salon_platform", "SELECT", "true", None),
    # holds
    ("holds", "salon_customer", "SELECT", OWN_CUSTOMER, None),
    ("holds", "salon_customer", "INSERT", None,
     f"{OWN_CUSTOMER} AND {OWN_TENANT} AND status = 'active'"),
    ("holds", "salon_customer", "UPDATE", OWN_CUSTOMER, f"{OWN_CUSTOMER} AND {OWN_TENANT}"),
    ("holds", "salon_platform", "SELECT", "true", None),
    ("holds", "salon_worker", "SELECT", OLD_HOLD, None),
    ("holds", "salon_worker", "DELETE", OLD_HOLD, None),
    # hold_items
    ("hold_items", "salon_customer", "SELECT", ITEM_OF_OWN_HOLD, None),
    ("hold_items", "salon_customer", "INSERT", None, f"{OWN_TENANT} AND {ITEM_OF_OWN_HOLD}"),
    ("hold_items", "salon_platform", "SELECT", "true", None),
    # stylist_claims: every customer reads the claims of the salon being booked; changes only
    # to its own rows, or to a claim that has run out (a replaced or abandoned hold).
    ("stylist_claims", "salon_customer", "SELECT", OWN_TENANT, None),
    ("stylist_claims", "salon_customer", "INSERT", None, f"{OWN_TENANT} AND ({CLAIM_OWNER})"),
    ("stylist_claims", "salon_customer", "UPDATE",
     f"{OWN_TENANT} AND (({CLAIM_OWNER}) OR ({EXPIRED_CLAIM}))",
     f"{OWN_TENANT} AND ({CLAIM_OWNER})"),
    ("stylist_claims", "salon_customer", "DELETE",
     f"{OWN_TENANT} AND (({CLAIM_OWNER}) OR ({EXPIRED_CLAIM}))", None),
    ("stylist_claims", "salon_platform", "SELECT", "true", None),
    ("stylist_claims", "salon_owner", "SELECT", "true", None),
    ("stylist_claims", "salon_worker", "SELECT", EXPIRED_CLAIM, None),
    ("stylist_claims", "salon_worker", "DELETE", EXPIRED_CLAIM, None),
)

READERS = "salon_tenant, salon_stylist, salon_customer, salon_platform"
GRANTS = (
    "USAGE ON SCHEMA booking TO salon_tenant, salon_stylist, salon_customer, salon_platform,"
    " salon_worker",
    f"SELECT ON booking.appointments TO {READERS}",
    "INSERT ON booking.appointments TO salon_customer",
    # A customer moves or cancels a booking; the owner marks the outcome.
    "UPDATE (branch_id, stylist_id, starts_at, ends_at, total, status, cancelled_at)"
    " ON booking.appointments TO salon_customer",
    "UPDATE (status) ON booking.appointments TO salon_tenant",
    "SELECT ON booking.appointment_items TO salon_tenant, salon_stylist, salon_customer,"
    " salon_platform",
    "INSERT, DELETE ON booking.appointment_items TO salon_customer",
    "SELECT ON booking.holds TO salon_customer, salon_platform, salon_worker",
    "INSERT ON booking.holds TO salon_customer",
    "UPDATE (status, confirm_request_id, appointment_id) ON booking.holds TO salon_customer",
    "DELETE ON booking.holds TO salon_worker",
    "SELECT ON booking.hold_items TO salon_customer, salon_platform",
    "INSERT ON booking.hold_items TO salon_customer",
    "SELECT ON booking.stylist_claims TO salon_customer, salon_platform, salon_worker",
    "INSERT, DELETE ON booking.stylist_claims TO salon_customer",
    "DELETE ON booking.stylist_claims TO salon_worker",
    "UPDATE (booking_key, hold_id, appointment_id, expires_at) ON booking.stylist_claims"
    " TO salon_customer",
    # The outbox row of a booking email names the appointment (G15 is 0002).
)

OUTBOX_FK = (
    "ALTER TABLE messaging.email_outbox ADD CONSTRAINT email_outbox_appointment_id_fkey"
    " FOREIGN KEY (tenant_id, appointment_id) REFERENCES booking.appointments (tenant_id, id)"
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
    _run(STATUS_TRIGGERS[0])
    _run(
        "CREATE TRIGGER appointments_status BEFORE UPDATE OF status ON booking.appointments"
        " FOR EACH ROW EXECUTE FUNCTION booking.check_appointment_status()"
    )
    _run(STATUS_TRIGGERS[1])
    _run(
        "CREATE TRIGGER holds_status BEFORE UPDATE OF status ON booking.holds"
        " FOR EACH ROW EXECUTE FUNCTION booking.check_hold_status()"
    )
    _run(SYNC_FUNCTION)
    _run(
        "CREATE CONSTRAINT TRIGGER appointments_claim_sync AFTER INSERT OR UPDATE"
        " ON booking.appointments DEFERRABLE INITIALLY DEFERRED FOR EACH ROW"
        " EXECUTE FUNCTION booking.check_appointment_claim()"
    )
    _run(
        "CREATE CONSTRAINT TRIGGER stylist_claims_claim_sync AFTER INSERT OR UPDATE OR DELETE"
        " ON booking.stylist_claims DEFERRABLE INITIALLY DEFERRED FOR EACH ROW"
        " EXECUTE FUNCTION booking.check_appointment_claim()"
    )
    _run(OUTBOX_FK)
    for table in NEW_TABLES:
        _run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    for table, role, command, using, check in POLICIES:
        statement = (
            f"CREATE POLICY {table}_{role}_{command.lower()} ON booking.{table}"
            f" FOR {command} TO {role}"
        )
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    for grant in GRANTS:
        _run(f"GRANT {grant}")


def downgrade() -> None:
    _run("ALTER TABLE messaging.email_outbox DROP CONSTRAINT email_outbox_appointment_id_fkey")
    for table in reversed(NEW_TABLES):
        _run(f"DROP TABLE {table}")
    for function in (
        "check_appointment_claim",
        "check_hold_status",
        "check_appointment_status",
    ):
        _run(f"DROP FUNCTION booking.{function}()")
