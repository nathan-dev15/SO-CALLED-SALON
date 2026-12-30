"""docs/API_CONTRACT.md and the routes of the app must name the same endpoints.

Why this exists: the frontend end-to-end suite runs against frontend/e2e/mock-backend.mjs, which
answers 200 for every path under /api/v1/partner, /api/v1/stylist and /api/v1/admin. A route that
the frontend calls and the API does not have (a renamed path, a missing method) therefore passes
every frontend test and fails in production. The contract is what the frontends and QA read, so it
has to be true. This test compares it with the live app in both directions. No database is used.

How the document is read (`parse_contract`): an endpoint is a code span `METHOD /path`, in a
heading or in the first cell of a table row. A bare method after it in the same cell
(`GET /x`, `PATCH`) shares its path. The "screen" tables list a path under a prefix, and their
last column says which methods exist: "read only" is GET; code spans naming methods list them (GET
is always there); anything else lists writable fields and means GET, POST and PATCH, the generic
management contract (create is POST, update is PATCH with the id in the body). The names of path
parameters do not matter: {id} and {tenant_id} are the same route.

When this fails, fix the document if the document is wrong. If the code is wrong, say so to the
Team Lead; a gap that is known and accepted goes in KNOWN_GAPS with its reason.
"""

import inspect
import re
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.routing import iter_route_contexts

from app.api.access import access_rules, public
from app.core.permissions import Role
from app.modules.campaigns import router as campaigns
from app.modules.fees import router as fees
from app.modules.memberships import router as memberships
from app.modules.offers import router as offers
from app.modules.reviews import router as reviews
from app.modules.rewards import router as rewards
from app.modules.salon_offers import router as salon_offers

ROOT = Path(__file__).parents[3]
CONTRACT = ROOT / "docs" / "API_CONTRACT.md"
FRONTEND_ENV_FILES = sorted((ROOT / "frontend" / "apps").glob("*/.env.example"))

# Routes of the platform itself. No frontend calls them, so the contract does not list them.
INFRASTRUCTURE = {
    ("GET", "/health/live"): "liveness probe of the load balancer",
    ("GET", "/health/ready"): "readiness probe: 503 until both database pools answer",
    ("GET", "/openapi.json"): "FastAPI's schema; switched off in production (app/main.py)",
    ("GET", "/docs"): "Swagger UI; switched off in production (app/main.py)",
    ("GET", "/docs/oauth2-redirect"): "Swagger UI helper; switched off in production (app/main.py)",
}

_DAY_OFF = (
    "docs/sprints/sprint-04/DAY_OFF_API.md (D-018 rule 6): the frontend is built on the e2e mock "
    "only. Only the table and the slot filter exist (app/db/days_off.py); no router, and "
    "app/core/permissions.py grants no day-off permission, so the real session hides the screens"
)
# Documented, used by the frontend, and not implemented. Each entry is a decision someone has to
# take (build it, hide the screen, or accept it); the list may only shrink. A route that gets
# implemented fails `test_known_gaps_are_still_gaps` until its entry is removed.
KNOWN_GAPS = {
    # /api/v1/admin/categories was here until S09-02 built it (app/modules/admin/router.py).
    ("GET", "/api/v1/stylist/day-off"): _DAY_OFF,
    ("POST", "/api/v1/stylist/day-off"): _DAY_OFF,
    ("DELETE", "/api/v1/stylist/day-off/{id}"): _DAY_OFF,
    ("GET", "/api/v1/partner/stylists/{stylist_id}/day-off"): _DAY_OFF,
    ("POST", "/api/v1/partner/stylists/{stylist_id}/day-off"): _DAY_OFF,
    ("DELETE", "/api/v1/partner/stylists/{stylist_id}/day-off/{id}"): _DAY_OFF,
}

# Variables of the frontend .env.example files that point at a path nobody serves and nothing reads.
UNUSED_FRONTEND_PATHS = {
    "TENANT_ADMIN_STAFF_PATH": "the owner Staff screen was removed in Sprint 1 (QA-1); "
    "features/management/config.ts has no staff module, so the variable is never read",
}

# Settings the app never requests bare: it appends this ending, so that is the route to look for.
FRONTEND_PREFIXES = {
    ("frontend/apps/admin/.env.example", "UPLOADS_PATH"): "/{id}/complete",
    ("frontend/apps/admin/.env.example", "PUBLIC_UPLOADS_PATH"): "/{id}",
    ("frontend/apps/web/.env.example", "PUBLIC_UPLOADS_PATH"): "/{id}",
}

# Screens whose API is not built yet. The exemption lapses by itself with the first route of the
# module, so whoever builds it has nothing to remove here.
_STUBS = {
    "fees": fees, "rewards": rewards, "memberships": memberships, "offers": offers,
    "salon-offers": salon_offers, "campaigns": campaigns, "reviews": reviews,
}
NOT_BUILT = {f"/api/v1/admin/{slug}" for slug, module in _STUBS.items() if not module.router.routes}

# Sections whose role the contract states in prose and not in a heading or a Role column.
SECTION_ROLES = {"Customer booking": Role.CUSTOMER.value}

METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
_SPAN = re.compile(r"`([^`]+)`")
_ENDPOINT = re.compile(rf"^({'|'.join(METHODS)}) (/[^\s?]*)(?:\?\S*)?$")
_PARAMETER = re.compile(r"\{[^}]*\}")
_NO_AUTH = re.compile(r"\bno auth\b", re.IGNORECASE)
_ROLES = {role.value for role in Role}


def shape(path: str) -> str:
    """The route without its parameter names."""
    return _PARAMETER.sub("{}", path)


def keyed(entries: dict[tuple[str, str], str]) -> dict[tuple[str, str], str]:
    return {(method, shape(path)): reason for (method, path), reason in entries.items()}


# ---------------------------------------------------------------------------
# The document
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Documented:
    method: str
    path: str
    line: int
    role: str | None  # a Role value, "PUBLIC", or None where the contract does not say

    @property
    def key(self) -> tuple[str, str]:
        return self.method, shape(self.path)

    def __str__(self) -> str:
        return f"{self.method} {self.path}    (docs/API_CONTRACT.md:{self.line})"


def _cells(row: str) -> list[str]:
    """The cells of a table row. A pipe inside a code span is written `\\|`."""
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", row.strip())[1:-1]]


def _role_in(text: str) -> str | None:
    if _NO_AUTH.search(text):
        return "PUBLIC"
    return next((span for span in _SPAN.findall(text) if span in _ROLES), None)


def _endpoints_in(text: str, line: int, role: str | None) -> list[Documented]:
    found: list[Documented] = []
    path = None
    for span in _SPAN.findall(text):
        match = _ENDPOINT.match(span.strip())
        if match:
            path = match[2]
            found.append(Documented(match[1], path, line, role))
        elif span in METHODS and path:  # "`GET /x`, `PATCH`": the same path
            found.append(Documented(span, path, line, role))
    return found


def _screen_methods(cell: str) -> list[str]:
    named = [span for span in _SPAN.findall(cell) if span in METHODS]
    if named:
        return ["GET", *named]
    if cell.lower().startswith("read only"):
        return ["GET"]
    return ["GET", "POST", "PATCH"]


def _table(rows: list[tuple[int, str]], section_role: str | None) -> list[Documented]:
    header = _cells(rows[0][1])
    screens = None  # (column of the path, prefix) in a table of screens
    for column, cell in enumerate(header):
        spans = _SPAN.findall(cell)
        if cell.lower().startswith("path under") and spans and spans[0].startswith("/"):
            screens = (column, spans[0].rstrip("/"))
    role_column = next((i for i, cell in enumerate(header) if cell.lower() == "role"), None)

    found: list[Documented] = []
    for line, row in rows[1:]:
        cells = _cells(row)
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue  # the line under the header
        if screens:
            column, prefix = screens
            names = _SPAN.findall(cells[column])
            if names:
                path = f"{prefix}/{names[0].strip('/')}"
                for method in _screen_methods(cells[-1]):
                    found.append(Documented(method, path, line, section_role))
            continue
        role = _role_in(cells[0])
        if role is None and role_column is not None:
            plain = cells[role_column].replace("`", "").strip()
            role = plain if plain in _ROLES else None
        found += _endpoints_in(cells[0], line, role or section_role)
    return found


def parse_contract(text: str) -> list[Documented]:
    lines = text.splitlines()
    found: list[Documented] = []
    section_role: str | None = None
    in_fence = False
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("```"):
            in_fence = not in_fence
        elif in_fence:
            pass
        elif line.startswith("#"):
            title = line.lstrip("#").strip()
            heading = _endpoints_in(line, index + 1, _role_in(line))
            found += heading
            # A heading that names an endpoint is complete in itself; the others open a section.
            section_role = None if heading else SECTION_ROLES.get(title) or _role_in(line)
        elif line.startswith("|"):
            start = index
            while index + 1 < len(lines) and lines[index + 1].startswith("|"):
                index += 1
            rows = [(number + 1, lines[number]) for number in range(start, index + 1)]
            found += _table(rows, section_role)
        index += 1
    return found


# ---------------------------------------------------------------------------
# The app
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Implemented:
    method: str
    path: str
    where: str
    role: str | None  # a Role value, "A|B" for several, "PUBLIC"; None for a route without a rule

    @property
    def key(self) -> tuple[str, str]:
        return self.method, shape(self.path)

    def __str__(self) -> str:
        return f"{self.method} {self.path}    ({self.where})"


def _where(endpoint) -> str:
    """`file:line` of the handler, from the repository root."""
    try:
        function = inspect.unwrap(endpoint)
        source = Path(inspect.getsourcefile(function)).resolve().relative_to(ROOT.resolve())
        return f"{source.as_posix()}:{inspect.getsourcelines(function)[1]}"
    except (OSError, TypeError, ValueError):
        return "source not found"


def _role_of(rules: set) -> str | None:
    if len(rules) != 1:
        return None
    [rule] = rules
    if rule is public:
        return "PUBLIC"
    return "|".join(sorted(role.value for role in rule.roles))


def implemented(app) -> dict[tuple[str, str], Implemented]:
    """Every route of the app, the API documentation pages included."""
    rules = {(method, path): found for method, path, found in access_rules(app)}
    routes: dict[tuple[str, str], Implemented] = {}
    for context in iter_route_contexts(app.routes):
        path = context.path or ""
        for method in sorted((context.methods or {"*"}) - {"HEAD", "OPTIONS"}):
            route = Implemented(
                method, path, _where(context.endpoint), _role_of(rules.get((method, path), set()))
            )
            routes[route.key] = route
    return routes


# ---------------------------------------------------------------------------
# The checks
# ---------------------------------------------------------------------------


@pytest.fixture
def contract() -> list[Documented]:
    return parse_contract(CONTRACT.read_text(encoding="utf-8"))


def test_the_contract_is_read(contract):
    """A changed layout of the document must not turn the checks below into empty ones."""
    keys = {entry.key for entry in contract}
    assert len(keys) > 50, f"only {len(keys)} endpoints found in {CONTRACT}"
    for expected in [
        ("POST", "/api/v1/auth/login"),  # heading
        ("GET", "/public/salons"),  # heading with "no auth"
        ("POST", "/api/v1/booking/holds"),  # first cell of a table
        ("PATCH", "/api/v1/admin/settings"),  # bare method after a path in one cell
        ("PATCH", "/api/v1/partner/working-hours"),  # screen table, writable fields
        ("GET", "/api/v1/partner/dashboard"),  # screen table, read only
        ("PATCH", "/api/v1/admin/tenants/{}/status"),  # parameter names are ignored
    ]:
        assert expected in keys


def test_the_contract_and_the_app_describe_the_same_endpoints(app, contract):
    live = implemented(app)
    known = keyed(KNOWN_GAPS)
    infrastructure = keyed(INFRASTRUCTURE)

    documented = {}
    for entry in contract:
        documented.setdefault(entry.key, entry)

    missing = [e for key, e in documented.items() if key not in live and key not in known]
    undocumented = [
        route for key, route in live.items() if key not in documented and key not in infrastructure
    ]

    problems = []
    if missing:
        problems.append(
            f"Documented but NOT implemented ({len(missing)}). A caller gets 404 or 405.\n"
            + "\n".join(f"  {entry}" for entry in missing)
        )
    if undocumented:
        problems.append(
            f"Implemented but NOT documented ({len(undocumented)}).\n"
            + "\n".join(f"  {route}" for route in undocumented)
        )
    if problems:
        pytest.fail(
            "docs/API_CONTRACT.md and the app disagree.\n\n"
            + "\n\n".join(problems)
            + "\n\nDocument the route, or fix the document. A route the code lacks is a defect to"
            " report; list it in KNOWN_GAPS only when the gap is known and decided.",
            pytrace=False,
        )


def test_documented_roles_match_the_declared_roles(app, contract):
    live = implemented(app)
    wrong = [
        f"  {entry}: the contract says {entry.role}, the code allows {live[entry.key].role}"
        f"    ({live[entry.key].where})"
        for entry in contract
        if entry.role and entry.key in live and live[entry.key].role != entry.role
    ]
    assert not wrong, "A route allows other callers than the contract says:\n" + "\n".join(wrong)


def frontend_paths() -> list[tuple[str, str, str]]:
    """(variable, path, file:line) of the API paths the two apps are configured with."""
    found = []
    for env in FRONTEND_ENV_FILES:
        where = env.relative_to(ROOT).as_posix()
        for number, line in enumerate(env.read_text(encoding="utf-8").splitlines(), 1):
            name, _, value = line.partition("=")
            if name.endswith(("_PATH", "_ENDPOINT")) and value.startswith("/"):
                found.append((name, value.strip(), f"{where}:{number}"))
    return found


def test_every_path_the_frontend_is_configured_with_exists(app):
    """`backend()` in both apps resolves these variables; a path nobody serves is a 404."""
    served = {path for _, path in implemented(app)}
    gaps = {path for _, path in keyed(KNOWN_GAPS)}
    configured = frontend_paths()
    assert len(configured) > 40, "the frontend .env.example files were not read"

    absent = [
        f"  {name}={path}    ({where})"
        for name, path, where in configured
        if shape(path + FRONTEND_PREFIXES.get((where.rsplit(":", 1)[0], name), ""))
        not in served | gaps | NOT_BUILT
        and name not in UNUSED_FRONTEND_PATHS
    ]
    assert not absent, "The frontend is configured with paths the API does not serve:\n" + (
        "\n".join(absent)
    )


def test_known_gaps_are_still_gaps(app, contract):
    live = implemented(app)
    documented = {entry.key for entry in contract}
    problems = []
    for method, path in keyed(KNOWN_GAPS):
        if (method, path) in live:
            problems.append(f"{method} {path} is implemented now: remove it from KNOWN_GAPS")
        if (method, path) not in documented:
            problems.append(f"{method} {path} is not in the contract: document it, or remove it")
    configured = {name for name, _, _ in frontend_paths()}
    problems += [
        f"{name} is gone from the .env.example files: remove it from UNUSED_FRONTEND_PATHS"
        for name in UNUSED_FRONTEND_PATHS
        if name not in configured
    ]
    assert not problems, "\n".join(problems)


def test_infrastructure_routes_exist_and_are_not_documented(app, contract):
    live = implemented(app)
    documented = {entry.key for entry in contract}
    for key in keyed(INFRASTRUCTURE):
        assert key in live, f"{key} is in INFRASTRUCTURE but the app has no such route"
        assert key not in documented, f"{key} is documented: remove it from INFRASTRUCTURE"


# ---------------------------------------------------------------------------
# The reader itself, on the layouts the contract really uses
# ---------------------------------------------------------------------------

SAMPLE = """\
# Contract

### `POST /a/login` (`VAR`)

### `GET /a/open` (`VAR`), no auth

## Customer booking

| Method and path | Variable |
|---|---|
| `POST /a/hold` | `HOLD` |
| `POST /a/register` (no auth) | `REGISTER` |
| `GET /a/list?limit=5` | `LIST` |

### Owner (role `TENANT_ADMIN`, permission prefix `x.`)

| Screen | Path under `/a/partner/` | Writable fields |
|---|---|---|
| dashboard | `dashboard` | read only |
| salon | `salon` | `name`, `phone` |
| plans | `plans` | `name`; update only: `PATCH` |
| ledger | `ledger` | assign only: `POST` |
| prices | `prices` | read only; `POST` answers 403 |

## Later

| Endpoint | Role | Body |
|---|---|---|
| `PATCH /a/t/{id}/status` | SUPER_ADMIN | `{"status": "a" \\| "b"}` |
| `GET /a/settings`, `PATCH` | SUPER_ADMIN | |

```
| `GET /a/inside-a-fence` | not read |
```

Prose such as `GET <path>?limit=50` or `POST /a/prose` is not a definition.
"""


def test_the_reader_understands_every_layout_of_the_contract():
    found = {(e.method, e.path): e.role for e in parse_contract(SAMPLE)}
    assert found == {
        ("POST", "/a/login"): None,
        ("GET", "/a/open"): "PUBLIC",
        ("POST", "/a/hold"): "CUSTOMER",
        ("POST", "/a/register"): "PUBLIC",
        ("GET", "/a/list"): "CUSTOMER",
        ("GET", "/a/partner/dashboard"): "TENANT_ADMIN",
        ("GET", "/a/partner/salon"): "TENANT_ADMIN",
        ("POST", "/a/partner/salon"): "TENANT_ADMIN",
        ("PATCH", "/a/partner/salon"): "TENANT_ADMIN",
        ("GET", "/a/partner/plans"): "TENANT_ADMIN",
        ("PATCH", "/a/partner/plans"): "TENANT_ADMIN",
        ("GET", "/a/partner/ledger"): "TENANT_ADMIN",
        ("POST", "/a/partner/ledger"): "TENANT_ADMIN",
        ("GET", "/a/partner/prices"): "TENANT_ADMIN",
        ("POST", "/a/partner/prices"): "TENANT_ADMIN",
        ("PATCH", "/a/t/{id}/status"): "SUPER_ADMIN",
        ("GET", "/a/settings"): "SUPER_ADMIN",
        ("PATCH", "/a/settings"): "SUPER_ADMIN",
    }
