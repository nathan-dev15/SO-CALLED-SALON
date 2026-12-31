"""DI-1, the bootstrap script and the catalogue checks of IS-1."""

from uuid import uuid4

import pytest
from sqlalchemy.engine import make_url

from app.db.base import SCHEMAS
from app.db.bootstrap import BootstrapError, bootstrap, login_passwords, write_env
from app.db.envfile import read_env_file
from app.db.roles import LOGIN_ROLES, MEMBERSHIPS, NOLOGIN_ROLES

TABLES = {
    "audit.events",
    "files.uploads",
    "booking.appointment_items",
    "booking.appointments",
    "booking.hold_items",
    "booking.holds",
    "booking.stylist_claims",
    "identity.credentials",
    "identity.email_codes",
    "identity.mfa_factors",
    "identity.one_time_tokens",
    "identity.platform_admins",
    "identity.rate_limits",
    "identity.sessions",
    "identity.users",
    "marketing.offer_services",
    "marketing.offers",
    "messaging.email_outbox",
    "platform.campaign_drafts",
    "platform.categories",
    "platform.fee_settings",
    "platform.fee_slabs",
    "platform.membership_plans",
    "platform.gst_codes",
    "platform.menu_items",
    "platform.tenant_categories",
    "platform.notification_reads",
    "platform.plans",
    "platform.reward_policies",
    "platform.settings",
    "salon.branches",
    "salon.closures",
    "salon.memberships",
    "salon.reviews",
    "salon.services",
    "salon.stylist_booking_rules",
    "salon.stylist_branches",
    "salon.stylist_date_hours",
    "salon.stylist_days_off",
    "salon.stylist_hours",
    "salon.stylist_service_exclusions",
    "salon.stylist_daily_limits",
    "salon.stylist_service_terms",
    "salon.stylist_time_blocks",
    "salon.stylists",
    "salon.tenants",
    "salon.working_hours",
}


def _leftovers(connection) -> list[str]:
    rows = connection.execute(
        "SELECT 'schema ' || nspname FROM pg_namespace WHERE nspname = ANY(%(s)s)"
        " UNION ALL SELECT 'policy ' || policyname FROM pg_policies"
        " UNION ALL SELECT 'default acl' FROM pg_default_acl",
        {"s": list(SCHEMAS)},
    ).fetchall()
    return [row[0] for row in rows]


def test_upgrade_downgrade_and_upgrade_an_empty_database(empty_db):
    with empty_db.superuser() as connection:
        assert _leftovers(connection) == []
    for _ in range(2):
        empty_db.upgrade()
        empty_db.check_drift()  # raises if the models and the migrations differ
        with empty_db.superuser() as connection:
            assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
                "0047",
            )
        empty_db.downgrade()
        with empty_db.superuser() as connection:
            assert _leftovers(connection) == []


def test_downgrade_one_step_keeps_the_schemas(empty_db):
    empty_db.upgrade()
    empty_db.downgrade("0001")
    with empty_db.superuser() as connection:
        tables = connection.execute(
            "SELECT count(*) FROM pg_tables WHERE schemaname = ANY(%s)", (list(SCHEMAS),)
        ).fetchone()
        assert tables == (0,)
    empty_db.upgrade()


def test_each_step_up_and_down(empty_db):
    """Every migration can be taken back on its own and applied again."""
    for revision, previous in (("0001", "base"), ("0002", "0001"), ("0003", "0002"),
                               ("0004", "0003"), ("0005", "0004"), ("0009", "0005"),
                               ("0010", "0009"), ("0011", "0010"), ("0012", "0011"),
                               ("0013", "0012"), ("0014", "0013"), ("0015", "0014"),
                               ("0016", "0015"), ("0017", "0016"), ("0018", "0017"),
                               ("0019", "0018"), ("0020", "0019"),
                               ("0021", "0020"), ("0022", "0021"), ("0023", "0022"),
                               ("0024", "0023"), ("0025", "0024"), ("0026", "0025"),
                               ("0027", "0026"), ("0028", "0027"),
                               ("0029", "0028"), ("0030", "0029"), ("0031", "0030"),
                               ("0032", "0031"), ("0033", "0032"), ("0034", "0033"),
                               ("0035", "0034"), ("0036", "0035"), ("0037", "0036"),
                               ("0038", "0037"),
                               ("0039", "0038"), ("0040", "0039"),
                               ("0041", "0040"), ("0042", "0041"), ("0043", "0042"),
                               ("0044", "0043"), ("0045", "0044"),
                               ("0046", "0045"), ("0047", "0046")):
        empty_db.upgrade(revision)
        empty_db.downgrade(previous)
        empty_db.upgrade(revision)
    empty_db.check_drift()


def test_bootstrap_can_run_again_and_installs_the_extensions(db, su):
    bootstrap(db.env, db.name)
    extensions = su.execute(
        "SELECT extname FROM pg_extension WHERE extname IN ('postgis', 'btree_gist')"
    ).fetchall()
    assert {row[0] for row in extensions} == {"postgis", "btree_gist"}


def test_every_table_has_forced_row_security_and_a_policy(su):
    rows = su.execute(
        "SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity,"
        " pg_get_userbyid(c.relowner),"
        " (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid)"
        " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE c.relkind IN ('r', 'p', 'v', 'm') AND n.nspname = ANY(%s)",
        (list(SCHEMAS),),
    ).fetchall()
    assert {row[0] for row in rows} == TABLES
    for table, enabled, forced, owner, policies in rows:
        assert owner == "salon_owner", table
        assert enabled and forced and policies > 0, table


def test_no_role_is_superuser_or_bypasses_row_security(su):
    roles = [*NOLOGIN_ROLES, *LOGIN_ROLES]
    rows = su.execute(
        "SELECT rolname, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolcanlogin"
        " FROM pg_roles WHERE rolname = ANY(%s)",
        (roles,),
    ).fetchall()
    assert len(rows) == len(roles)
    for name, *privileged, can_login in rows:
        assert not any(privileged), name
        assert can_login == (name in LOGIN_ROLES), name


def test_memberships_are_exactly_the_designed_ones_and_never_inherited(su):
    rows = su.execute(
        "SELECT member.rolname, grp.rolname, m.inherit_option, m.set_option, m.admin_option"
        " FROM pg_auth_members m"
        " JOIN pg_roles member ON member.oid = m.member"
        " JOIN pg_roles grp ON grp.oid = m.roleid"
        " WHERE member.rolname LIKE 'salon\\_%'"
    ).fetchall()
    assert {(member, group) for member, group, *_ in rows} == {
        (member, str(group)) for member, groups in MEMBERSHIPS.items() for group in groups
    }
    assert all(options == [False, True, False] for _, _, *options in rows)


def test_nothing_is_granted_to_public_and_nobody_may_truncate(su):
    public = su.execute(
        "SELECT n.nspname, o.name FROM pg_namespace n JOIN ("
        "  SELECT relnamespace AS ns, relname::text AS name, relacl AS acl FROM pg_class"
        "  UNION ALL SELECT pronamespace, proname::text,"
        "    coalesce(proacl, acldefault('f', proowner)) FROM pg_proc"
        "  UNION ALL SELECT oid, nspname::text, nspacl FROM pg_namespace"
        ") o ON o.ns = n.oid, aclexplode(o.acl) a"
        " WHERE n.nspname = ANY(%s) AND a.grantee = 0",
        (list(SCHEMAS),),
    ).fetchall()
    assert public == []
    truncate = su.execute(
        "SELECT r.rolname, t.schemaname || '.' || t.tablename FROM pg_roles r, pg_tables t"
        " WHERE r.rolname LIKE 'salon\\_%%' AND r.rolname <> 'salon_owner'"
        " AND t.schemaname = ANY(%s)"
        " AND has_table_privilege(r.oid, format('%%I.%%I', t.schemaname, t.tablename),"
        " 'TRUNCATE')",
        (list(SCHEMAS),),
    ).fetchall()
    assert truncate == []


# S select, I insert, U update, D delete: on the table or at least one column.
PRIVILEGES = {
    "identity.users": {
        "auth": "SIU", "customer": "SU", "tenant": "S", "stylist": "S", "platform": "SU",
        "worker": "S", "operator": "SIU",
    },
    "identity.credentials": {"auth": "SIUD", "operator": "SIUD", "platform": "SU"},
    "identity.email_codes": {"auth": "SIU", "worker": "SU"},
    "identity.platform_admins": {"platform": "S", "operator": "SID"},
    "identity.mfa_factors": {"platform": "SU", "operator": "SIUD"},
    "identity.sessions": {"auth": "SIU", "platform": "SIU", "worker": "SD", "operator": "SUD"},
    "identity.one_time_tokens": {"auth": "SIUD", "worker": "SUD", "operator": "SD"},
    "identity.rate_limits": {"ratelimit": "SIU", "worker": "SD"},
    "audit.events": {
        "auth": "I", "tenant": "I", "stylist": "I", "customer": "I", "platform": "SI",
        "operator": "I",
    },
    "messaging.email_outbox": {
        "auth": "I", "tenant": "I", "customer": "I", "platform": "I", "worker": "SUD",
    },
    "platform.categories": {"public": "S", "tenant": "S", "customer": "S", "platform": "SIU"},
    "platform.plans": {"tenant": "S", "platform": "SIU"},
    "platform.settings": {"public": "S", "platform": "SU"},
    # Super Admin's commercial configuration (0029-0031, 0033). Nobody else reads it yet.
    "platform.fee_slabs": {"platform": "SIUD"},
    "platform.fee_settings": {"platform": "SU"},
    "platform.reward_policies": {"platform": "SIUD"},
    "platform.membership_plans": {"platform": "SIUD"},
    "platform.campaign_drafts": {"platform": "SIUD"},
    "platform.menu_items": {"platform": "SIUD"},
    "platform.gst_codes": {"platform": "SIUD"},
    # The owner picks the salon's category from it (0041).
    "platform.tenant_categories": {"public": "S", "tenant": "S", "platform": "SIUD"},
    "platform.notification_reads": {"platform": "SI"},
    # Moderated by Super Admin, who changes `status` only (0034).
    "salon.reviews": {"tenant": "S", "platform": "SU"},
    "salon.tenants": {
        "public": "S", "customer": "S", "tenant": "SU", "stylist": "S", "platform": "SIU",
        "worker": "S",
    },
    "salon.memberships": {"auth": "S", "tenant": "SIU", "platform": "SIU"},
    "salon.branches": {
        "public": "S", "customer": "S", "tenant": "SIU", "stylist": "S", "platform": "SIU",
        "worker": "S",
    },
    "salon.services": {
        "public": "S", "customer": "S", "tenant": "SIU", "stylist": "S", "platform": "S",
    },
    "salon.stylists": {
        "public": "S", "auth": "S", "customer": "S", "tenant": "SIU", "stylist": "SU",
        "platform": "S",
    },
    "salon.stylist_branches": {
        "public": "S", "customer": "S", "tenant": "SID", "stylist": "S", "platform": "S",
    },
    "salon.working_hours": {
        "customer": "S", "tenant": "SIUD", "stylist": "S", "platform": "S",
    },
    "salon.stylist_hours": {
        "customer": "S", "tenant": "SIUD", "stylist": "SIUD", "platform": "S",
    },
    "salon.closures": {
        "customer": "S", "tenant": "SIUD", "stylist": "S", "platform": "S",
    },
    # 0009 and, for the customer's columns, 0042.
    "salon.stylist_days_off": {
        "customer": "S", "tenant": "SIUD", "stylist": "SIUD", "platform": "S",
    },
    "salon.stylist_date_hours": {
        "customer": "S", "tenant": "SIUD", "stylist": "S", "platform": "S",
    },
    "salon.stylist_time_blocks": {
        "customer": "S", "tenant": "SIUD", "stylist": "S", "platform": "S",
    },
    "salon.stylist_booking_rules": {
        "customer": "S", "tenant": "SIU", "stylist": "S", "platform": "S",
    },
    "salon.stylist_service_exclusions": {
        "public": "S", "customer": "S", "tenant": "SID", "stylist": "S", "platform": "S",
    },
    "salon.stylist_service_terms": {
        "public": "S", "customer": "S", "tenant": "SIUD", "stylist": "S", "platform": "S",
    },
    "salon.stylist_daily_limits": {
        "customer": "S", "tenant": "SIUD", "stylist": "S", "platform": "S",
    },
    # salon_public reads ready rows only (0021): finished files are public by a
    # Product Owner decision — docs/uploads/PUBLIC_FILES.md.
    "files.uploads": {
        "public": "S",
        "customer": "SIU", "tenant": "SIU", "stylist": "SIU", "platform": "SIU",
    },
    # Offers are marketing copy: salon_public reads live, in-window rows of listed
    # salons so the public salon page can show them (0022).
    # Super Admin deletes only its own draft campaigns (0032).
    "marketing.offers": {
        "public": "S", "customer": "S", "tenant": "SIU", "stylist": "S", "platform": "SIUD",
    },
    "marketing.offer_services": {
        "public": "S", "customer": "S", "tenant": "SID", "stylist": "S", "platform": "S",
    },
}
GROUPS = ("public", "auth", "tenant", "stylist", "customer", "ratelimit", "platform")
ALL_ROLES = (*GROUPS, "worker", "operator", "api", "admin_api", "migrator")


@pytest.mark.parametrize("table", sorted(PRIVILEGES))
def test_table_privileges_match_the_contract(su, table):
    for role in ALL_ROLES:
        granted = ""
        for letter, privilege in zip("SIUD", ("SELECT", "INSERT", "UPDATE", "DELETE"), strict=True):
            function = "has_table_privilege" if letter == "D" else "has_any_column_privilege"
            if su.execute(
                f"SELECT {function}(%s, %s, %s)", (f"salon_{role}", table, privilege)
            ).fetchone()[0]:
                granted += letter
        assert granted == PRIVILEGES[table].get(role, ""), f"salon_{role} on {table}"


def test_bootstrap_refuses_a_url_for_another_role(db):
    env = dict(db.env, DATABASE_URL=db.env["MIGRATION_DATABASE_URL"])
    with pytest.raises(BootstrapError) as caught:
        login_passwords(env)
    assert "DATABASE_URL" in str(caught.value)
    assert make_url(db.env["MIGRATION_DATABASE_URL"]).password not in str(caught.value)


def test_write_env_adds_only_missing_urls_with_random_passwords(tmp_path):
    path = tmp_path / ".env"
    kept = f"postgresql+psycopg://salon_api:{uuid4().hex}@localhost/socalled_dev"
    path.write_text(f"DATABASE_URL={kept}", encoding="utf-8")
    added = write_env(path, read_env_file(path), "socalled_dev")
    values = read_env_file(path)
    assert added == [name for name in LOGIN_ROLES.values() if name != "DATABASE_URL"]
    assert values["DATABASE_URL"] == kept
    passwords = login_passwords(values)
    assert len(set(passwords.values())) == len(LOGIN_ROLES)
    assert write_env(path, values, "socalled_dev") == []
