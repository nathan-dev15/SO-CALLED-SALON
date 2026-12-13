"""Request id, request log line, no-store default and the last-resort 500."""

import logging
import re
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response
from app.core.logging import request_id_var

logger = logging.getLogger("app.request")

# The caller's id is logged, so anything outside this shape is replaced.
_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _route_template(scope: Scope) -> str:
    """The matched route's template. Never the raw path: ids and tokens stay out of logs."""
    # FastAPI keeps the path including any include_router prefix here; `route` lacks it.
    matched = scope.get("fastapi", {}).get("effective_route_context") or scope.get("route")
    return getattr(matched, "path", None) or "<unmatched>"


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied = Headers(scope=scope).get("x-request-id", "")
        request_id = supplied if _REQUEST_ID.fullmatch(supplied) else uuid.uuid4().hex
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        context_token = request_id_var.set(request_id)
        started = time.perf_counter()
        status: int | None = None

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers.setdefault("Cache-Control", "no-store")
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            # Not re-raised: the server would log the traceback with its message.
            logger.error("Unhandled error", exc_info=True)
            if status is None:
                await error_response(request_id, 500)(scope, receive, send_with_headers)
        finally:
            logger.info(
                "Request handled",
                extra={
                    "method": scope["method"],
                    "route": _route_template(scope),
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    "user_id": state.get("user_id"),
                    "tenant_id": state.get("tenant_id"),
                },
            )
            request_id_var.reset(context_token)
