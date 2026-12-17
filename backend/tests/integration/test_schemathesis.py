"""T9 (Vikram part): Schemathesis property-based tests for booking routes.

Runs Schemathesis against POST /api/v1/booking/* and GET/DELETE /api/v1/customer/*,
confirming the API never returns an unexpected 5xx for any generated input.

Only the booking + customer path prefix is exercised (not auth, catalog, or admin routes).
"""

import pytest
import schemathesis
import schemathesis.checks

from app.core.permissions import Role

from .conftest import People, bearer, caller_headers, token_for

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def booking_schema(app):
    """OpenAPI schema for the full app; filtering is applied on the LazySchema below."""
    return schemathesis.openapi.from_asgi("/openapi.json", app)


@pytest.fixture
def _cust_token(client, settings, su):
    """A valid CUSTOMER bearer token; re-created per test so the user exists in the DB."""
    p = People(su)
    cust = p.add()
    return token_for(client, cust.email, Role.CUSTOMER, headers=caller_headers(settings))


# ---------------------------------------------------------------------------
# Schemathesis parametrised test – booking + customer routes only
# ---------------------------------------------------------------------------

# Apply the path filter on the LazySchema so Schemathesis only exercises the
# routes added in T3–T5.  Filtering on the LazySchema (not inside the fixture)
# is the correct Schemathesis 4.x pattern.
schema = schemathesis.pytest.from_fixture("booking_schema").include(
    path_regex=r"^/api/v1/(booking|customer)"
)


@schema.parametrize()
def test_booking_routes_no_server_error(case, _cust_token, settings):
    """Every generated request to a booking route must NOT produce a 5xx response.

    Schemathesis generates valid and invalid inputs.  Client errors (4xx) are
    expected; server errors (5xx) indicate a bug.  We explicitly restrict checks
    to `not_a_server_error` so that undocumented-status-code findings (ST103)
    for routes that only declare 200/422 do not cause false failures.
    """
    extra_headers = {**caller_headers(settings), **bearer(_cust_token)}
    case.call_and_validate(
        headers=extra_headers,
        checks=[schemathesis.checks.not_a_server_error],
    )
