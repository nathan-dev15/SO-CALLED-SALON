"""Application factory. Run with: uvicorn app.main:create_app --factory"""

from fastapi import FastAPI

from app.api import health
from app.api.access import assert_access_declared
from app.core.config import Settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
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
    )
    app.state.settings = settings

    register_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.router)

    assert_access_declared(app)  # default deny: refuse to start with an unguarded route
    return app
