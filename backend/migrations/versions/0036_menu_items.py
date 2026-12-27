"""Menu entries of the four portals, managed by Super Admin.

A record only: no portal reads this table yet, so a wrong edit cannot lock anyone out. It is
seeded with the screens that exist today.

Revision ID: 0036
Revises: 0035
"""

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

SEED = """
    INSERT INTO platform.menu_items (portal, label, route, position) VALUES
    ('customer', 'Explore', '/', 1),
    ('customer', 'Discover', '/discover', 2),
    ('customer', 'For salons', '/for-salons', 3),
    ('customer', 'Bookings', '/account/appointments', 4),
    ('customer', 'Profile', '/account/profile', 5),
    ('salon', 'Dashboard', '/partner/dashboard', 1),
    ('salon', 'Appointments', '/partner/appointments', 2),
    ('salon', 'Calendar', '/partner/calendar', 3),
    ('salon', 'Stylist calendar', '/partner/stylist-calendar', 4),
    ('salon', 'Stylists', '/partner/stylists', 5),
    ('salon', 'Services', '/partner/services', 6),
    ('salon', 'Working hours', '/partner/working-hours', 7),
    ('salon', 'Holidays', '/partner/holidays', 8),
    ('salon', 'Customers', '/partner/customers', 9),
    ('salon', 'Subscriptions', '/partner/subscriptions', 10),
    ('salon', 'Salon profile', '/partner/salon', 11),
    ('stylist', 'Dashboard', '/stylist/dashboard', 1),
    ('stylist', 'Appointments', '/stylist/appointments', 2),
    ('stylist', 'Calendar', '/stylist/calendar', 3),
    ('stylist', 'Availability', '/stylist/availability', 4),
    ('stylist', 'Days off', '/stylist/day-off', 5),
    ('stylist', 'Profile', '/stylist/profile', 6),
    ('admin', 'Overview', '/dashboard', 1),
    ('admin', 'Salons & tenants', '/dashboard/tenants', 2),
    ('admin', 'Global categories', '/dashboard/categories', 3),
    ('admin', 'Appointments', '/dashboard/appointments', 4),
    ('admin', 'Users', '/dashboard/users', 5),
    ('admin', 'Stylists', '/dashboard/stylists', 6),
    ('admin', 'Subscription plans', '/dashboard/plans', 7),
    ('admin', 'Platform fees', '/dashboard/fees', 8),
    ('admin', 'Reward policy', '/dashboard/rewards', 9),
    ('admin', 'Customer memberships', '/dashboard/memberships', 10),
    ('admin', 'Offers & promotions', '/dashboard/offers', 11),
    ('admin', 'Salon service offers', '/dashboard/salon-offers', 12),
    ('admin', 'Growth & campaigns', '/dashboard/campaigns', 13),
    ('admin', 'Review moderation', '/dashboard/reviews', 14),
    ('admin', 'Notifications', '/dashboard/notifications', 15),
    ('admin', 'Dynamic menus', '/dashboard/menus', 16),
    ('admin', 'System configuration', '/dashboard/settings', 17),
    ('admin', 'Reports & insights', '/dashboard/reports', 18),
    ('admin', 'Audit logs', '/dashboard/audit', 19)
"""


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    _run(r"""
        CREATE TABLE platform.menu_items (
            id uuid NOT NULL DEFAULT gen_random_uuid(),
            portal text NOT NULL,
            label text NOT NULL,
            route text NOT NULL,
            position integer NOT NULL DEFAULT 0,
            active boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT menu_items_pkey PRIMARY KEY (id),
            CONSTRAINT menu_items_portal_route_key UNIQUE (portal, route),
            CONSTRAINT menu_items_portal CHECK (portal IN ('customer', 'salon', 'stylist', 'admin')),
            CONSTRAINT menu_items_label CHECK (char_length(label) BETWEEN 1 AND 60),
            CONSTRAINT menu_items_route CHECK (
                char_length(route) <= 120 AND route ~ '^/([a-z0-9-]+(/[a-z0-9-]+)*)?$'),
            CONSTRAINT menu_items_position CHECK (position BETWEEN 0 AND 999)
        )
    """)
    # Seeded before row security is forced, which binds salon_owner too.
    _run(SEED)
    _run(
        "CREATE TRIGGER set_updated_at BEFORE UPDATE ON platform.menu_items"
        " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()"
    )
    _run("ALTER TABLE platform.menu_items ENABLE ROW LEVEL SECURITY")
    _run("ALTER TABLE platform.menu_items FORCE ROW LEVEL SECURITY")
    for command, clause in (
        ("select", "USING (true)"),
        ("insert", "WITH CHECK (true)"),
        ("update", "USING (true) WITH CHECK (true)"),
        ("delete", "USING (true)"),
    ):
        _run(
            f"CREATE POLICY menu_items_salon_platform_{command} ON platform.menu_items"
            f" FOR {command.upper()} TO salon_platform {clause}"
        )
    _run("GRANT SELECT, INSERT, UPDATE, DELETE ON platform.menu_items TO salon_platform")


def downgrade() -> None:
    _run("DROP TABLE platform.menu_items")
