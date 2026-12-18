"""Health, routing, error format, headers and request logging."""

import logging

import pytest
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from app.api.access import public
from app.api.health import database_ready
from app.core.config import Environment, Settings
from app.core.errors import AppError
from app.main import create_app

SECRET = "s3cret-value-must-not-appear"


class _FakeDbError(Exception):
    """Stands in for a driver error: only `sqlstate` is read by the handler."""

    def __init__(self, sqlstate: str) -> None:
        self.sqlstate = sqlstate


class Body(BaseModel):
    number: int


@pytest.fixture
def probe(app):
    router = APIRouter(prefix="/probe", dependencies=[Depends(public)])

    @router.post("/body/{item}")
    def body(item: str, payload: Body):
        return {}

    @router.get("/boom")
    def boom():
        raise RuntimeError(f"query failed for {SECRET}")

    @router.get("/refused")
    def refused():
        raise AppError(429, headers={"Retry-After": "30"})

    @router.get("/named")
    def named():
        raise AppError(422, code="too_late", message="Too late to cancel")

    @router.get("/http")
    def http_error():
        raise HTTPException(409, detail=f"duplicate {SECRET}")

    @router.get("/integrity/{sqlstate}")
    def integrity(sqlstate: str):
        # A real statement never carries a secret; only bound parameters could, and the
        # engine is configured with `hide_parameters=True` (app/db/session.py) for those.
        raise IntegrityError("insert into t", {}, _FakeDbError(sqlstate))

    @router.get("/cached")
    def cached(request: Request):
        request.state.user_id = "user-1"
        request.state.tenant_id = "tenant-1"
        from fastapi.responses import JSONResponse

        return JSONResponse([], headers={"Cache-Control": "public, max-age=60"})

    app.include_router(router)
    return TestClient(app)


def assert_error(response, status, code):
    assert response.status_code == status
    error = response.json()["error"]
    assert set(error) == {"code", "message", "request_id"}
    assert error["code"] == code
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_live_is_ok(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["Cache-Control"] == "no-store"


def test_ready_is_unavailable_until_there_is_a_database(client):
    assert_error(client.get("/health/ready"), 503, "unavailable")


def test_ready_is_ok_when_the_database_check_passes(app, client):
    app.dependency_overrides[database_ready] = lambda: True
    assert client.get("/health/ready").status_code == 200


def test_a_trailing_slash_is_not_redirected(client):
    response = client.get("/health/live/", follow_redirects=False)
    assert_error(response, 404, "not_found")


def test_unknown_path_and_method_use_the_error_format(client):
    assert_error(client.get("/nothing"), 404, "not_found")
    response = client.post("/health/live")
    assert_error(response, 405, "method_not_allowed")
    assert response.headers["Allow"] == "GET"


@pytest.mark.parametrize("content", [f'{{"number": "{SECRET}"}}', f"not json {SECRET}"])
def test_validation_errors_do_not_echo_input(probe, content):
    response = probe.post(
        "/probe/body/1", content=content, headers={"Content-Type": "application/json"}
    )
    assert_error(response, 422, "validation_error")
    assert SECRET not in response.text


def test_app_errors_keep_their_code_message_and_headers(probe):
    response = probe.get("/probe/refused")
    assert_error(response, 429, "rate_limited")
    assert response.headers["Retry-After"] == "30"

    named = probe.get("/probe/named")
    assert_error(named, 422, "too_late")
    assert named.json()["error"]["message"] == "Too late to cancel"


@pytest.mark.parametrize(
    ("sqlstate", "status"),
    [("23514", 422), ("23505", 409), ("23P01", 409)],  # check, unique, exclusion
)
def test_a_caller_caused_constraint_violation_logs_only_the_sqlstate(
    probe, caplog, sqlstate, status
):
    """S4-T10 Bug 2: a CHECK violation (23514) used to reach the caller as a bare 422 with
    no trace in the logs. Every mapped sqlstate must now get a log line, without the
    driver's message (it can repeat bound values, as `SECRET` here stands in for).
    """
    caplog.set_level(logging.WARNING)
    response = probe.get(f"/probe/integrity/{sqlstate}")
    assert_error(response, status, "validation_error" if status == 422 else "conflict")
    assert sqlstate in caplog.text
    assert SECRET not in caplog.text


def test_an_unmapped_constraint_violation_is_a_500_with_the_traceback_logged(probe, caplog):
    response = probe.get("/probe/integrity/40001")  # not in _SQLSTATE_STATUS
    assert_error(response, 500, "internal_error")
    assert "Constraint violation" in caplog.text


def test_http_exception_detail_is_not_returned(probe):
    response = probe.get("/probe/http")
    assert_error(response, 409, "conflict")
    assert SECRET not in response.text


def test_unhandled_error_is_a_plain_500_and_the_message_is_not_logged(probe, log_lines):
    response = probe.get("/probe/boom")
    assert_error(response, 500, "internal_error")
    assert SECRET not in response.text
    assert "Traceback" not in response.text

    [error] = [e for e in log_lines.entries("app.request") if e["level"] == "ERROR"]
    assert error["exception"] == "RuntimeError"
    assert error["request_id"] == response.headers["X-Request-ID"]
    assert any("boom" in frame for frame in error["stack"])
    assert SECRET not in "".join(log_lines.raw)


def test_request_id_from_the_caller_is_kept(client, log_lines):
    response = client.get("/health/live", headers={"X-Request-ID": "web-123_abc.4"})
    assert response.headers["X-Request-ID"] == "web-123_abc.4"
    assert log_lines.entries("app.request")[0]["request_id"] == "web-123_abc.4"


@pytest.mark.parametrize("supplied", ["", "a b", "x" * 65, '{"level":"ERROR"}'])
def test_an_unsafe_request_id_is_replaced(client, supplied):
    response = client.get("/health/live", headers={"X-Request-ID": supplied})
    request_id = response.headers["X-Request-ID"]
    assert request_id != supplied
    assert len(request_id) == 32


def test_request_log_has_the_route_template_and_no_sensitive_values(probe, log_lines):
    probe.post(
        f"/probe/body/{SECRET}?token={SECRET}",
        json={"number": 1, "password": SECRET},
        headers={"Authorization": f"Bearer {SECRET}", "X-BFF-Key": SECRET},
    )
    probe.get(f"/{SECRET}")

    handled, unmatched = log_lines.entries("app.request")
    assert handled["route"] == "/probe/body/{item}"
    assert handled["method"] == "POST"
    assert handled["status"] == 200
    assert handled["duration_ms"] >= 0
    assert unmatched["route"] == "<unmatched>"
    assert SECRET not in "".join(e for e in log_lines.raw if '"app.request"' in e)


def test_request_log_route_includes_the_include_prefix(app, log_lines):
    router = APIRouter()

    @router.get("/salons/{salon_id}", dependencies=[Depends(public)])
    def salon(salon_id: str):
        return {}

    app.include_router(router, prefix="/api/v1")
    TestClient(app).get("/api/v1/salons/abc")

    [entry] = log_lines.entries("app.request")
    assert entry["route"] == "/api/v1/salons/{salon_id}"


def test_request_log_carries_user_and_tenant_when_set(probe, log_lines):
    response = probe.get("/probe/cached")
    assert response.headers["Cache-Control"] == "public, max-age=60"
    [entry] = log_lines.entries("app.request")
    assert (entry["user_id"], entry["tenant_id"]) == ("user-1", "tenant-1")


@pytest.mark.parametrize(("environment", "status"), [("production", 404), ("development", 200)])
def test_api_docs_are_off_in_production(environment, status):
    client = TestClient(create_app(Settings(environment=Environment(environment))))
    assert client.get("/openapi.json").status_code == status
    assert client.get("/docs").status_code == status
