"""Fixed role-to-permission map (design A3, section 5).

Names are the frontend's (`features/management/config.ts`). A permission that is not
granted hides the screen. Customers have none and are authorised by role.
"""

from collections.abc import Iterable, Mapping
from enum import StrEnum
from types import MappingProxyType


class Role(StrEnum):
    CUSTOMER = "CUSTOMER"
    TENANT_ADMIN = "TENANT_ADMIN"
    STYLIST = "STYLIST"
    BRANCH = "BRANCH"  # one branch of a business, signing in with a User ID
    SUPER_ADMIN = "SUPER_ADMIN"


def _grant(prefix: str, *, read: Iterable[str], write: Iterable[str]) -> frozenset[str]:
    return frozenset(
        [f"{prefix}.{screen}.read" for screen in read]
        + [f"{prefix}.{screen}.write" for screen in write]
    )


_OWNER_WRITES = (
    "salon", "branches", "services", "stylists", "stylist-pricing", "working-hours", "holidays",
    "offers",
)
# Super Admin configuration and moderation screens, each read and write.
_COMMERCIAL = (
    "fees", "gst_codes", "rewards", "memberships", "offers", "salon_offers", "campaigns",
    "reviews", "menus", "notifications", "tenant_categories",
)

ROLE_PERMISSIONS: Mapping[Role, frozenset[str]] = MappingProxyType(
    {
        Role.CUSTOMER: frozenset(),
        Role.TENANT_ADMIN: _grant(
            "tenant_admin",
            read=(
                "dashboard",
                *_OWNER_WRITES,
                "categories",
                "customers",
                "subscriptions",
                "calendar",
                "stylist-calendar",
                "appointments",
            ),
            write=(*_OWNER_WRITES, "appointments"),
        ),
        # The owner's Branches and Stylists screens, limited to the branch by the database.
        Role.BRANCH: _grant(
            "tenant_admin", read=("branches", "stylists"), write=("stylists",)
        ),
        Role.STYLIST: _grant(
            "stylist",
            read=("dashboard", "appointments", "calendar", "availability", "day-off", "profile"),
            write=("availability", "day-off", "profile"),
        ),
        Role.SUPER_ADMIN: _grant(
            "super_admin",
            read=(
                "tenants",
                "plans",
                "subscriptions",
                "categories",
                "dashboard",
                "users",
                "audit",
                "reports",
                "settings",
                *_COMMERCIAL,
            ),
            write=("tenants", "plans", "subscriptions", "categories", "settings", *_COMMERCIAL),
        ),
    }
)
