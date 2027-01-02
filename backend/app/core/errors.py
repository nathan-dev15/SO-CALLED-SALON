"""The one error shape: {"error": {"code", "message", "request_id"}}.

A refusal may put further fields beside those three with `AppError.extra`.
"""

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException

logger = logging.getLogger("app.error")

_DEFAULTS: dict[int, tuple[str, str]] = {
    400: ("bad_request", "Bad request"),
    401: ("unauthorized", "Authentication failed"),
    403: ("forbidden", "Not allowed"),
    404: ("not_found", "Not found"),
    405: ("method_not_allowed", "Method not allowed"),
    409: ("conflict", "Conflict with the current state"),
    422: ("validation_error", "Request validation failed"),
    429: ("rate_limited", "Too many requests"),
    500: ("internal_error", "Internal error"),
    503: ("unavailable", "Service unavailable"),
}


# Constraint violations a caller can cause: a duplicate or an overlap, and a refused value.
_SQLSTATE_STATUS = {"23505": 409, "23P01": 409, "23514": 422}


class AppError(Exception):
    """A refusal raised by services and dependencies. `message` is shown to the caller."""

    def __init__(
        self,
        status_code: int,
        *,
        code: str | None = None,
        message: str | None = None,
        headers: Mapping[str, str] | None = None,
        extra: Mapping[str, Any] | None = None,  # JSON values only
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers
        self.extra = extra
        super().__init__(status_code, code)


def error_response(
    request_id: str | None,
    status_code: int,
    *,
    code: str | None = None,
    message: str | None = None,
    headers: Mapping[str, str] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> JSONResponse:
    default_code, default_message = _DEFAULTS.get(status_code, ("error", "Request failed"))
    body = {
        **(extra or {}),
        "code": code or default_code,
        "message": message or default_message,
        "request_id": request_id or "",
    }
    return JSONResponse({"error": body}, status_code=status_code, headers=headers)


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


async def _handle_app_error(request: Request, error: AppError) -> JSONResponse:
    return error_response(
        _request_id(request),
        error.status_code,
        code=error.code,
        message=error.message,
        headers=error.headers,
        extra=error.extra,
    )


async def _handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
    # `detail` is ignored on purpose: it can repeat input.
    return error_response(_request_id(request), error.status_code, headers=error.headers)


async def _handle_validation_error(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    return error_response(_request_id(request), 422)


async def _handle_database_unavailable(request: Request, error: Exception) -> JSONResponse:
    logger.error("Database unavailable", exc_info=error)  # the message is not written
    return error_response(_request_id(request), 503)


async def _handle_integrity_error(request: Request, error: IntegrityError) -> JSONResponse:
    sqlstate = getattr(error.orig, "sqlstate", None)
    status = _SQLSTATE_STATUS.get(sqlstate, 500)
    if status == 500:
        logger.error("Constraint violation", exc_info=error)  # the message is not written
    else:
        # A 422/409 is a caller mistake, not a server fault, but a line naming the sqlstate
        # (never the message: it can repeat bound values) keeps a CHECK/exclusion violation
        # from going unnoticed, as a 422 with no sqlstate did before (S4-T10 Bug 2).
        logger.warning("Constraint violation sqlstate=%s status=%d", sqlstate, status)
    return error_response(_request_id(request), status)


async def _handle_data_error(request: Request, error: DataError) -> JSONResponse:
    # A request value could not be represented in the database: a NUL (U+0000) in text, which
    # psycopg refuses before the server sees it (so there is no sqlstate), or a data exception
    # PostgreSQL itself raised (SQLSTATE class 22, e.g. a bad number or timestamp). Both come
    # from the caller's own values, so the answer is 422, not a server fault. The sqlstate is
    # logged (never the message: it can repeat bound values); anything else stays a 500.
    sqlstate = getattr(error.orig, "sqlstate", None)
    if sqlstate is None or sqlstate.startswith("22"):
        logger.warning("Data error sqlstate=%s status=422", sqlstate)
        return error_response(_request_id(request), 422)
    logger.error("Unexpected data error", exc_info=error)  # the message is not written
    return error_response(_request_id(request), 500)


def register_error_handlers(app: FastAPI) -> None:
    # Unhandled exceptions are turned into a 500 by RequestContextMiddleware.
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(HTTPException, _handle_http_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(IntegrityError, _handle_integrity_error)
    app.add_exception_handler(DataError, _handle_data_error)
    app.add_exception_handler(OperationalError, _handle_database_unavailable)
    app.add_exception_handler(PoolTimeoutError, _handle_database_unavailable)
