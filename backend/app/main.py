"""Application factory. Run with: uvicorn app.main:create_app --factory"""

import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health
from app.api.access import assert_access_declared
from app.api.services import build_services
from app.core.config import Settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.modules.account import router as account_router
from app.modules.admin import router as admin_router
from app.modules.availability import day_off_router
from app.modules.availability import owner_router as owner_availability_router
from app.modules.availability import router as availability_router
from app.modules.billing.router import admin_router as billing_admin_router
from app.modules.billing.router import partner_router as billing_partner_router
from app.modules.booking import router as booking_router
from app.modules.booking.dashboard_router import (
    admin_dashboard_router,
    owner_dashboard_router,
    stylist_dashboard_router,
)
from app.modules.booking.owner_router import owner_router
from app.modules.booking.owner_router import stylist_router as booking_stylist_router
from app.modules.booking.router import customer_router
from app.modules.branches import router as branches_router
from app.modules.campaigns import router as campaigns_router
from app.modules.catalog import router as catalog_router
from app.modules.customer import router as customer_account_router
from app.modules.fees import router as fees_router
from app.modules.gst import router as gst_router
from app.modules.home import public_router as home_public_router
from app.modules.identity import admin_account_router
from app.modules.identity import router as identity_router
from app.modules.identity.memberships import MembershipDirectory
from app.modules.memberships import router as memberships_router
from app.modules.menus import router as menus_router
from app.modules.notifications import router as notifications_router
from app.modules.offers import router as offers_router
from app.modules.pricing import router as pricing_router
from app.modules.reviews import router as reviews_router
from app.modules.rewards import router as rewards_router
from app.modules.salon_offers import router as salon_offers_router
from app.modules.salons import public_router
from app.modules.salons import router as salons_router
from app.modules.staff import router as staff_router
from app.modules.tenant_categories import public as tenant_categories_public
from app.modules.tenant_categories import router as tenant_categories_router
from app.modules.tenants import router as tenants_router
from app.modules.uploads import router as uploads_router


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    app.state.services.dispose()


def create_app(
    settings: Settings | None = None,
    *,
    memberships: MembershipDirectory | None = None,
    clock: Callable[[], float] = time.time,
) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)

    documented = not settings.is_production
    app = FastAPI(
        title="SO-CALLED SALON API",
        # The frontend treats any redirect as an error.
        redirect_slashes=False,
        openapi_url="/openapi.json" if documented else None,
        docs_url="/docs" if documented else None,
        redoc_url=None,
        lifespan=_lifespan,
    )
    app.state.settings = settings
    app.state.services = build_services(settings, memberships, clock)

    register_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.router)
    app.include_router(identity_router.router)
    app.include_router(admin_account_router.router)
    app.include_router(public_router.router)
    app.include_router(home_public_router.router)
    app.include_router(tenant_categories_public.router)
    app.include_router(customer_router)
    app.include_router(customer_account_router.router)
    app.include_router(account_router.router)
    app.include_router(owner_router)
    app.include_router(booking_stylist_router)
    app.include_router(owner_dashboard_router)
    app.include_router(stylist_dashboard_router)
    app.include_router(admin_dashboard_router)
    app.include_router(billing_admin_router)
    app.include_router(billing_partner_router)
    for module in (
        salons_router,
        branches_router,
        catalog_router,
        pricing_router,
        staff_router,
        availability_router,
        owner_availability_router,
        day_off_router,
        tenants_router,
        admin_router,
        booking_router,
        uploads_router,
        fees_router,
        gst_router,
        rewards_router,
        memberships_router,
        offers_router,
        salon_offers_router,
        campaigns_router,
        reviews_router,
        menus_router,
        tenant_categories_router,
        notifications_router,
    ):
        app.include_router(module.router)

    assert_access_declared(app)  # default deny: refuse to start with an unguarded route
    return app
