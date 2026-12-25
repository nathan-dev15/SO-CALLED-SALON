"""Offers and promotions: `marketing.offers` and `marketing.offer_services` (S09-03).

Schema only. The routes and services are Vikram's; nothing here depends on them.

Two scopes in one table, as the prototype shows two offer lists that are the same
record seen from two sides (SO-CALLED-SALON-Prototype-v4.7.html):

  * `DB.offers` / `adminOffers()` — "Offers & promotions ... platform-funded
    campaigns", columns Offer, Eligibility, Benefit, Status, e.g.
    `['Pongal offer', 'Chennai', '₹10 off', 'Draft']`. These rows have no tenant:
    `tenant_id IS NULL`.
  * `DB.serviceOffers` / `manageServiceOffers()` — "Create service discounts,
    packages and Happy Hours", owned by one salon and moderated by Super Admin.
    These rows name their tenant.

A new schema rather than an existing one: `salon` is documented as "every table is
tenant owned" and `platform` as "written by Super Admin only"; an offer is both or
either, and the prototype's growth page (packages, sponsored, referrals,
last-minute deals) will want the same home.

The columns follow the prototype's own offer record:
    {id, shopId, name, services:[...], kind:'Percent'|'Flat'|'Fixed price', value,
     start, end, staff:'Any stylist'|<name>, from:'09:00', to:'20:00',
     status:'Active'|'Paused', moderation:'Approved'|'Blocked'}
plus `Draft` from the platform offer list and `Eligibility` from its table head.
`offerLive()` is the predicate the read policies below mirror: active, approved and
inside the date window.

Money is numeric(10,2), the precision of `platform.plans.price` and
`salon.services.price`. A percentage is numeric(5,2), so the two can never be
confused; exactly one of the three value columns is set, enforced by a CHECK.

Check constraints and the row-security policies live here only; autogenerate does
not compare them, matching the style of 0004, 0007 and 0020.

Revision ID: 0022
Revises: 0021
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

NEW_TABLES = ("marketing.offers", "marketing.offer_services")

# Every role that evaluates a policy on these tables.
SCHEMA_ROLES = (
    "salon_public, salon_tenant, salon_stylist, salon_customer, salon_platform"
)

OFFERS = """
    CREATE TABLE marketing.offers (
        id uuid NOT NULL DEFAULT gen_random_uuid(),
        tenant_id uuid,
        stylist_id uuid,
        name text NOT NULL,
        eligibility text NOT NULL DEFAULT '',
        discount_type text NOT NULL,
        amount_off numeric(10,2),
        percent_off numeric(5,2),
        fixed_price numeric(10,2),
        status text NOT NULL DEFAULT 'draft',
        moderation text NOT NULL DEFAULT 'approved',
        starts_on date NOT NULL,
        ends_on date NOT NULL,
        daily_from_minute integer NOT NULL DEFAULT 0,
        daily_to_minute integer NOT NULL DEFAULT 1440,
        redemption_limit integer,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT offers_pkey PRIMARY KEY (id),
        CONSTRAINT offers_tenant_id_id_key UNIQUE (tenant_id, id),
        CONSTRAINT offers_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES salon.tenants (id),
        CONSTRAINT offers_stylist_id_fkey FOREIGN KEY (tenant_id, stylist_id)
            REFERENCES salon.stylists (tenant_id, id),
        CONSTRAINT offers_name CHECK (char_length(name) BETWEEN 1 AND 120),
        CONSTRAINT offers_eligibility CHECK (char_length(eligibility) <= 255),
        CONSTRAINT offers_discount_type CHECK (
            discount_type IN ('amount', 'percent', 'fixed_price')),
        -- Exactly one value column, and it is the one the type names.
        CONSTRAINT offers_discount_value CHECK (
            (discount_type = 'amount'
                AND amount_off IS NOT NULL AND percent_off IS NULL AND fixed_price IS NULL)
            OR (discount_type = 'percent'
                AND percent_off IS NOT NULL AND amount_off IS NULL AND fixed_price IS NULL)
            OR (discount_type = 'fixed_price'
                AND fixed_price IS NOT NULL AND amount_off IS NULL AND percent_off IS NULL)),
        CONSTRAINT offers_amount_off CHECK (amount_off IS NULL OR amount_off > 0),
        CONSTRAINT offers_percent_off CHECK (
            percent_off IS NULL OR (percent_off > 0 AND percent_off <= 100)),
        CONSTRAINT offers_fixed_price CHECK (fixed_price IS NULL OR fixed_price >= 0),
        CONSTRAINT offers_status CHECK (status IN ('draft', 'active', 'paused')),
        CONSTRAINT offers_moderation CHECK (moderation IN ('approved', 'blocked')),
        CONSTRAINT offers_validity CHECK (starts_on <= ends_on),
        CONSTRAINT offers_daily_window CHECK (
            daily_from_minute >= 0 AND daily_from_minute < daily_to_minute
            AND daily_to_minute <= 1440),
        CONSTRAINT offers_redemption_limit CHECK (
            redemption_limit IS NULL OR redemption_limit > 0),
        -- A platform campaign has no tenant, so it can name no stylist either. Without
        -- this the composite foreign key above would not be checked at all (MATCH SIMPLE
        -- skips a row with any null key column).
        CONSTRAINT offers_stylist_needs_tenant CHECK (
            stylist_id IS NULL OR tenant_id IS NOT NULL)
    )
"""

# The eligible services of a salon-funded offer: the prototype's `services:[0]`,
# "Eligible services (select package items)". Composite keys within the tenant, like
# salon.stylist_branches, so a row can never reach another tenant's service. tenant_id
# is NOT NULL here: a platform campaign names an audience ("Chennai"), never a salon's
# own service list.
OFFER_SERVICES = """
    CREATE TABLE marketing.offer_services (
        tenant_id uuid NOT NULL,
        offer_id uuid NOT NULL,
        service_id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT offer_services_pkey PRIMARY KEY (tenant_id, offer_id, service_id),
        CONSTRAINT offer_services_tenant_id_fkey FOREIGN KEY (tenant_id)
            REFERENCES salon.tenants (id),
        CONSTRAINT offer_services_offer_id_fkey FOREIGN KEY (tenant_id, offer_id)
            REFERENCES marketing.offers (tenant_id, id),
        CONSTRAINT offer_services_service_id_fkey FOREIGN KEY (tenant_id, service_id)
            REFERENCES salon.services (tenant_id, id)
    )
"""

INDEXES = (
    # The salon portal's own list: its offers, newest expiry first, filtered by status.
    "CREATE INDEX offers_tenant_id_idx ON marketing.offers (tenant_id, status, ends_on DESC)",
    # The marketplace: only live rows are ever listed, so the index holds only those.
    "CREATE INDEX offers_live_idx ON marketing.offers (starts_on, ends_on)"
    " WHERE status = 'active' AND moderation = 'approved'",
    # Super Admin's platform campaign list.
    "CREATE INDEX offers_platform_idx ON marketing.offers (status, ends_on DESC)"
    " WHERE tenant_id IS NULL",
    "CREATE INDEX offers_stylist_id_idx ON marketing.offers (tenant_id, stylist_id)"
    " WHERE stylist_id IS NOT NULL",
    "CREATE INDEX offer_services_service_id_idx ON marketing.offer_services"
    " (tenant_id, service_id)",
)

OWN_TENANT = "tenant_id = app.current_tenant_id()"
PLATFORM_OWNED = "tenant_id IS NULL"

# The business date, as app/modules/booking/dashboard_repository.py reads it. The
# prototype compares `o.start <= today() && today() <= o.end` against the salon's day.
TODAY = "(now() AT TIME ZONE 'Asia/Kolkata')::date"

# `offerLive()` of the prototype, minus the saving > 0 part, which the CHECK constraints
# above already guarantee.
LIVE = (
    "status = 'active' AND moderation = 'approved'"
    f" AND starts_on <= {TODAY} AND {TODAY} <= ends_on"
)
# A platform campaign belongs to no salon; a salon's offer is visible only while the
# tenants policy of the calling role makes that salon visible (the 0004 idiom).
VISIBLE_TENANT = (
    f"({PLATFORM_OWNED}"
    " OR EXISTS (SELECT 1 FROM salon.tenants t WHERE t.id = offers.tenant_id))"
)
PUBLISHED = f"{LIVE} AND {VISIBLE_TENANT}"

# The offers policy of the calling role decides which parent rows exist for it.
VISIBLE_OFFER = (
    "EXISTS (SELECT 1 FROM marketing.offers o WHERE o.id = offer_services.offer_id)"
)

# (table, role, command, USING, WITH CHECK). A command without a policy is refused, so
# nobody deletes an offer: the prototype pauses or blocks one, and the house pattern
# deactivates rather than deletes (services, stylists, branches).
POLICIES = (
    # An unauthenticated marketplace visitor reads live, in-window offers of listed
    # salons, and nothing else: the public salon page shows `shopOfferSection(shop)`.
    ("offers", "salon_public", "SELECT", PUBLISHED, None),
    ("offers", "salon_customer", "SELECT", PUBLISHED, None),
    ("offers", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("offers", "salon_tenant", "INSERT", None, OWN_TENANT),
    ("offers", "salon_tenant", "UPDATE", OWN_TENANT, OWN_TENANT),
    # Read only: the stylist portal's offer history lists its salon's offers.
    ("offers", "salon_stylist", "SELECT", OWN_TENANT, None),
    ("offers", "salon_platform", "SELECT", "true", None),
    # Super Admin creates platform campaigns only; the prototype's admin offer page has
    # no create button for a salon's offer, only Approve/Block.
    ("offers", "salon_platform", "INSERT", None, PLATFORM_OWNED),
    ("offers", "salon_platform", "UPDATE", "true", "true"),
    ("offer_services", "salon_public", "SELECT", VISIBLE_OFFER, None),
    ("offer_services", "salon_customer", "SELECT", VISIBLE_OFFER, None),
    ("offer_services", "salon_tenant", "SELECT", OWN_TENANT, None),
    ("offer_services", "salon_tenant", "INSERT", None, OWN_TENANT),
    ("offer_services", "salon_tenant", "DELETE", OWN_TENANT, None),
    ("offer_services", "salon_stylist", "SELECT", OWN_TENANT, None),
    ("offer_services", "salon_platform", "SELECT", "true", None),
)

# Everything but redemption_limit, which is the owner's own capacity planning and is
# meaningless to a visitor without a count of redemptions (which no table holds yet).
VISITOR_COLUMNS = (
    "id, tenant_id, stylist_id, name, eligibility, discount_type, amount_off,"
    " percent_off, fixed_price, status, moderation, starts_on, ends_on,"
    " daily_from_minute, daily_to_minute, created_at, updated_at"
)
# No tenant_id: an offer can never be moved to another salon. No moderation: the salon
# cannot approve its own offer.
TENANT_UPDATES = (
    "stylist_id, name, eligibility, discount_type, amount_off, percent_off,"
    " fixed_price, status, starts_on, ends_on, daily_from_minute, daily_to_minute,"
    " redemption_limit"
)
# Super Admin moderates every offer and edits its own campaigns. Not tenant_id, and not
# stylist_id: which of a salon's stylists honours an offer is the salon's business.
PLATFORM_UPDATES = (
    "name, eligibility, discount_type, amount_off, percent_off, fixed_price, status,"
    " moderation, starts_on, ends_on, daily_from_minute, daily_to_minute,"
    " redemption_limit"
)

GRANTS = (
    f"USAGE ON SCHEMA marketing TO {SCHEMA_ROLES}",
    f"SELECT ({VISITOR_COLUMNS}) ON marketing.offers TO salon_public, salon_customer",
    "SELECT ON marketing.offers TO salon_tenant, salon_stylist, salon_platform",
    "INSERT ON marketing.offers TO salon_tenant, salon_platform",
    f"UPDATE ({TENANT_UPDATES}) ON marketing.offers TO salon_tenant",
    f"UPDATE ({PLATFORM_UPDATES}) ON marketing.offers TO salon_platform",
    f"SELECT ON marketing.offer_services TO {SCHEMA_ROLES}",
    "INSERT, DELETE ON marketing.offer_services TO salon_tenant",
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run("CREATE SCHEMA marketing")
    _run(OFFERS)
    _run(OFFER_SERVICES)
    for statement in INDEXES:
        _run(statement)
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON marketing.offers"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    for table in NEW_TABLES:
        _run(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        _run(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    for table, role, command, using, check in POLICIES:
        statement = (
            f"CREATE POLICY {table}_{role}_{command.lower()} ON marketing.{table}"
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
    # The child first: its policies read marketing.offers.
    for table in reversed(NEW_TABLES):
        _run(f"DROP TABLE {table}")  # drops its policies and indexes with it
    _run("DROP SCHEMA marketing")
