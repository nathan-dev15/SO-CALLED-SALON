"""A stylist's own price, duration and buffer for a service, the most appointments a stylist takes
in a day, and the buffer kept free after a booking.

No terms row means the service's price and duration with no buffer; no limit row means unlimited.
Every booking made before this has a buffer of 0, so its claim is unchanged and nothing is
rewritten. The claim of a booking now runs to the end of its buffer, so the one overlap rule on
the claims also keeps the buffer free. The CHECK constraints, policies and the claim trigger live
here; autogenerate does not compare them.

Revision ID: 0046
Revises: 0045
"""

from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None

TABLES = {
    "stylist_service_terms": """
    CREATE TABLE salon.stylist_service_terms (
        tenant_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        service_id uuid NOT NULL,
        price numeric(10,2),
        duration_minutes integer,
        buffer_minutes integer NOT NULL DEFAULT 0,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT stylist_service_terms_pkey PRIMARY KEY (tenant_id, stylist_id, service_id),
        CONSTRAINT stylist_service_terms_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT stylist_service_terms_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT stylist_service_terms_service_id_fkey FOREIGN KEY (tenant_id, service_id)
            REFERENCES salon.services (tenant_id, id),
        CONSTRAINT stylist_service_terms_price CHECK (price >= 0),
        CONSTRAINT stylist_service_terms_duration CHECK (duration_minutes BETWEEN 1 AND 1440),
        CONSTRAINT stylist_service_terms_buffer CHECK (buffer_minutes BETWEEN 0 AND 120)
    )
    """,
    "stylist_daily_limits": """
    CREATE TABLE salon.stylist_daily_limits (
        tenant_id uuid NOT NULL,
        stylist_id uuid NOT NULL,
        daily_limit integer NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT stylist_daily_limits_pkey PRIMARY KEY (tenant_id, stylist_id),
        CONSTRAINT stylist_daily_limits_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT stylist_daily_limits_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT stylist_daily_limits_daily_limit CHECK (daily_limit BETWEEN 1 AND 100)
    )
    """,
}
INDEX = (
    "CREATE INDEX stylist_service_terms_service_id_idx"
    " ON salon.stylist_service_terms (tenant_id, service_id)"
)
BOOKINGS = ("holds", "appointments")

OWN_TENANT = "tenant_id = app.current_tenant_id()"
OWN_ROWS = f"{OWN_TENANT} AND stylist_id = app.current_stylist_id()"

GRANTS = (
    "SELECT ON salon.stylist_service_terms TO salon_tenant, salon_stylist, salon_customer,"
    " salon_platform",
    "INSERT, DELETE ON salon.stylist_service_terms TO salon_tenant",
    "UPDATE (price, duration_minutes, buffer_minutes) ON salon.stylist_service_terms"
    " TO salon_tenant",
    "SELECT ON salon.stylist_daily_limits TO salon_tenant, salon_stylist, salon_customer,"
    " salon_platform",
    "INSERT, DELETE ON salon.stylist_daily_limits TO salon_tenant",
    "UPDATE (daily_limit) ON salon.stylist_daily_limits TO salon_tenant",
    # The marketplace shows the lowest price anybody charges: who, which service, how much.
    "SELECT (tenant_id, stylist_id, service_id, price) ON salon.stylist_service_terms"
    " TO salon_public",
    "SELECT (tenant_id, stylist_id, service_id) ON salon.stylist_service_exclusions"
    " TO salon_public",
    # A reschedule may move a booking to a stylist with another buffer.
    "UPDATE (buffer_minutes) ON booking.appointments TO salon_customer",
)
PUBLIC_TABLES = ("stylist_service_terms", "stylist_service_exclusions")

# The function of 0007 with `claim end` as the only difference.
SYNC_FUNCTION = """
CREATE OR REPLACE FUNCTION booking.check_appointment_claim() RETURNS trigger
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
    SELECT a.status, a.stylist_id, a.starts_at, {end} AS claim_end INTO appt
    FROM booking.appointments a WHERE a.id = target;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT count(*) INTO matching FROM booking.stylist_claims c
    WHERE c.appointment_id = target AND c.stylist_id = appt.stylist_id
        AND c.during = tstzrange(appt.starts_at, appt.claim_end, '[)');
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
END_WITH_BUFFER = "a.ends_at + make_interval(mins => a.buffer_minutes)"
END_BEFORE = "a.ends_at"


def _policies(table: str):
    """(role, command, USING, WITH CHECK)."""
    bookable = (
        f"salon.is_bookable_tenant({table}.tenant_id) AND EXISTS (SELECT 1 FROM"
        f" salon.stylists s WHERE s.tenant_id = {table}.tenant_id"
        f" AND s.id = {table}.stylist_id AND s.active)"
    )
    yield "salon_customer", "SELECT", bookable, None
    yield "salon_platform", "SELECT", "true", None
    yield "salon_stylist", "SELECT", OWN_ROWS, None
    yield "salon_tenant", "SELECT", OWN_TENANT, None
    yield "salon_tenant", "INSERT", None, OWN_TENANT
    yield "salon_tenant", "UPDATE", OWN_TENANT, OWN_TENANT
    yield "salon_tenant", "DELETE", OWN_TENANT, None


def _public_visible(table: str) -> str:
    """The stylists policy of salon_public already requires an active stylist of a listed salon."""
    return (
        f"EXISTS (SELECT 1 FROM salon.stylists s WHERE s.tenant_id = {table}.tenant_id"
        f" AND s.id = {table}.stylist_id)"
    )


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    # ALTER TABLE takes an exclusive lock on the booking tables: give up rather than queue for it.
    _run("SET LOCAL lock_timeout = '5s'")
    for table in BOOKINGS:
        _run(
            f"ALTER TABLE booking.{table}"
            " ADD COLUMN buffer_minutes integer NOT NULL DEFAULT 0,"
            f" ADD CONSTRAINT {table}_buffer CHECK (buffer_minutes BETWEEN 0 AND 120)"
        )
    _run(SYNC_FUNCTION.replace("{end}", END_WITH_BUFFER))
    for table, create in TABLES.items():
        _run(create)
        _run(f"ALTER TABLE salon.{table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE salon.{table} FORCE ROW LEVEL SECURITY")
        for role, command, using, check in _policies(table):
            statement = (
                f"CREATE POLICY {table}_{role}_{command.lower()} ON salon.{table}"
                f" FOR {command} TO {role}"
            )
            if using:
                statement += f" USING ({using})"
            if check:
                statement += f" WITH CHECK ({check})"
            _run(statement)
        _run(
            f"CREATE TRIGGER set_updated_at BEFORE UPDATE ON salon.{table}"
            " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
        )
    for table in PUBLIC_TABLES:
        _run(
            f"CREATE POLICY {table}_salon_public_select ON salon.{table}"
            f" FOR SELECT TO salon_public USING ({_public_visible(table)})"
        )
    _run(INDEX)
    for grant in GRANTS:
        _run(f"GRANT {grant}")


def downgrade() -> None:
    _run("DROP POLICY stylist_service_exclusions_salon_public_select"
         " ON salon.stylist_service_exclusions")
    _run("REVOKE SELECT (tenant_id, stylist_id, service_id) ON salon.stylist_service_exclusions"
         " FROM salon_public")
    for table in reversed(TABLES):
        _run(f"DROP TABLE salon.{table}")
    # A claim made with a buffer is left as it is; only the check goes back.
    _run(SYNC_FUNCTION.replace("{end}", END_BEFORE))
    _run("REVOKE UPDATE (buffer_minutes) ON booking.appointments FROM salon_customer")
    for table in BOOKINGS:
        _run(f"ALTER TABLE booking.{table} DROP COLUMN buffer_minutes")
