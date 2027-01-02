"""Database role names (DATABASE_DESIGN.md 3.1). The migrations grant to these names."""

from enum import StrEnum


class DbRole(StrEnum):
    """Group roles that a transaction can take with `SET LOCAL ROLE`."""

    PUBLIC = "salon_public"
    AUTH = "salon_auth"
    TENANT = "salon_tenant"
    STYLIST = "salon_stylist"
    CUSTOMER = "salon_customer"
    BRANCH = "salon_branch"
    RATELIMIT = "salon_ratelimit"
    PLATFORM = "salon_platform"


OWNER_ROLE = "salon_owner"

API_ROLES = frozenset(
    {
        DbRole.PUBLIC,
        DbRole.AUTH,
        DbRole.TENANT,
        DbRole.STYLIST,
        DbRole.CUSTOMER,
        DbRole.BRANCH,
        DbRole.RATELIMIT,
    }
)
ADMIN_API_ROLES = frozenset({DbRole.PLATFORM, DbRole.AUTH, DbRole.RATELIMIT})

# Login role -> environment variable holding its connection URL.
LOGIN_ROLES = {
    "salon_api": "DATABASE_URL",
    "salon_admin_api": "ADMIN_DATABASE_URL",
    "salon_migrator": "MIGRATION_DATABASE_URL",
    "salon_worker": "WORKER_DATABASE_URL",
    "salon_operator": "OPERATOR_DATABASE_URL",
}

# Login role -> group roles it may switch to. Membership is never inherited.
MEMBERSHIPS = {
    "salon_api": API_ROLES,
    "salon_admin_api": ADMIN_API_ROLES,
    "salon_migrator": frozenset({OWNER_ROLE}),
    "salon_worker": frozenset(),
    "salon_operator": frozenset(),
}

NOLOGIN_ROLES = (OWNER_ROLE, *sorted(DbRole))
