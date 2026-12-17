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
from app.modules.customer import router as customer_router
from app.modules.identity import router as identity_router
from app.modules.identity.memberships import MembershipDirectory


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
    app.include_router(customer_router.router)

    assert_access_declared(app)  # default deny: refuse to start with an unguarded route
    return app
