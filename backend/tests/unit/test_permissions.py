"""The map matches design section 5 and only uses names the frontend knows."""

import re
from pathlib import Path

import pytest

from app.core.permissions import ROLE_PERMISSIONS, Role

FRONTEND = Path(__file__).parents[3] / "frontend" / "apps"


def expected(prefix, read_only, read_write):
    names = {f"{prefix}.{screen}.read" for screen in (*read_only, *read_write)}
    return names | {f"{prefix}.{screen}.write" for screen in read_write}


def test_owner_permissions():
    assert ROLE_PERMISSIONS[Role.TENANT_ADMIN] == expected(
        "tenant_admin",
        ["dashboard", "categories", "customers", "subscriptions", "calendar", "stylist-calendar"],
        ["salon", "branches", "services", "stylists", "stylist-pricing", "working-hours",
         "holidays", "appointments"],
    )


def test_stylist_permissions():
    assert ROLE_PERMISSIONS[Role.STYLIST] == expected(
        "stylist",
        ["dashboard", "appointments", "calendar"],
        ["availability", "day-off", "profile"],
    )


def test_super_admin_permissions():
    assert ROLE_PERMISSIONS[Role.SUPER_ADMIN] == expected(
        "super_admin",
        ["dashboard", "users", "audit", "reports"],
        [
            "tenants", "plans", "subscriptions", "categories", "settings",
            "fees", "gst_codes", "rewards", "memberships", "offers", "salon_offers",
            "campaigns", "reviews", "menus", "notifications", "tenant_categories",
        ],
    )


def test_customers_have_no_permissions():
    assert ROLE_PERMISSIONS[Role.CUSTOMER] == frozenset()


def test_the_map_cannot_be_changed_at_run_time():
    with pytest.raises(TypeError):
        ROLE_PERMISSIONS[Role.CUSTOMER] = frozenset({"super_admin.users.read"})


@pytest.mark.parametrize(
    ("app_name", "role"),
    [("web", Role.TENANT_ADMIN), ("web", Role.STYLIST), ("admin", Role.SUPER_ADMIN)],
)
def test_every_granted_name_exists_in_the_frontend(app_name, role):
    config = FRONTEND / app_name / "features" / "management" / "config.ts"
    known = set(re.findall(r'"(?:permission|writePermission)":\s*"([^"]+)"', config.read_text()))
    assert known, "no permission names were read from the frontend"
    assert ROLE_PERMISSIONS[role] <= known
