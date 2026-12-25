# Centralized logging & error monitoring — design for approval

Prepared by Arjun for Product Owner approval, 2026-12-25. **Nothing here is
built yet.** This answers the 12 required deliverables, after inspecting what
the codebase already does. Approve (or amend) before any implementation.

---

## 0. What already exists — so we extend, not reinvent

Three of the brief's pillars are already partly built. The plan builds on them.

| Already in the repo | Where | Covers which part of the brief |
|---|---|---|
| **JSON structured logs** to stdout: `time, level, logger, message, request_id, method, route, status, duration_ms, user_id, tenant_id, exception type, stack frames` | `app/core/logging.py` (`JsonFormatter`) | §3 schema (most of it), §6 logger |
| **Request-id middleware** — generates a request id, **accepts a client-supplied `X-Request-ID`**, and **echoes `X-Request-ID` on every response** | `app/core/middleware.py` (`RequestContextMiddleware`) | §4 correlation workflow (half-done) |
| **One error envelope** `{error:{code,message,request_id}}` returned to the client | `app/core/errors.py` | §4 step 4 (id already reaches the frontend) |
| **Append-only `audit.events`** table — ids + non-personal values, `request_id`, BRIN index on time, RLS-ready | `app/db/models/audit.py` | the model for a queryable store (§7) |
| **Next.js route error boundaries** `error.tsx`, `global-error.tsx`, `not-found.tsx` rendering `ErrorNotice` | `apps/web/app/` | §5 error boundary (UI only; no logging yet) |

**So the real new work is:** (a) route logs by module into files **and/or** a
queryable store; (b) a Super Admin monitoring dashboard with a backing table +
API; (c) a frontend logging service + ingest endpoint; (d) the correlation-ID
second half; (e) Docker-persistent storage. Most of §3 and §4 are a small
extension, not a build.

### Three things in the brief that collide with the codebase — decisions needed

1. **"Error message" + "stack trace" in logs (§3) vs the existing rule that
   exception messages are *never* logged.** `logging.py` deliberately records
   the exception **type and stack frames but not `str(exc)`**, because a
   SQLAlchemy or validation message can carry raw SQL values or user input —
   that's a data-safety feature, not an oversight. **Resolution I recommend:**
   log a *developer-written* safe message (the `message=` argument), plus
   exception type, module, file:line and stack frames — but never the raw
   exception string. The dashboard shows the safe message and the stack;
   PII-bearing values never enter a log. This satisfies "identify the root
   cause" without regressing the safety property. Needs your OK because it's a
   deliberate narrowing of the brief's "Error message" field.

2. **Date-wise/module-wise local files (§2) vs stdout-JSON (12-factor).** The
   current design logs to stdout, which is the correct default under Docker —
   and the brief itself warns "do not assume local container storage is
   persistent" and "multiple workers must not corrupt files." Writing many
   per-module files from multiple Uvicorn workers is exactly where file
   logging corrupts. **Resolution I recommend (see §2/§11):** keep stdout-JSON
   as the source of truth; write **errors** additionally to a **Postgres store**
   (the dashboard reads this, queryable, RLS-protected); and offer the
   date/module **file tree as an optional mirror** on a persistent volume via a
   single-writer queue. The dashboard never reads files. If you specifically
   want the files to be the primary store, say so — I'll build it, but with a
   `QueueHandler` + one writer process to avoid corruption, and the dashboard
   then parses files, which is slower and loses cross-filtering.

3. **Environments & roles don't match the brief.** The `Environment` enum is
   `development / test / production` — there is no `QA` or `UAT`. And there are
   four roles — `CUSTOMER, TENANT_ADMIN, STYLIST, SUPER_ADMIN` — no
   `SALON_ADMIN`. I'll log the raw `APP_ENV` string (so QA/UAT work the moment
   they're added to the enum) and map "Salon Admin" → `TENANT_ADMIN`. Flag if
   you'd rather I extend the enum now.

---

## 1. Logging architecture (deliverable 1)

```
                    ┌──────────────────────── Frontend (web, admin) ───────────────────────┐
  browser error ──▶ │  logger service  ──▶  POST /api/v1/client-logs  (batched, throttled)  │
  window.onerror    │  (ErrorBoundary, interceptor, window handlers)                        │
  unhandledreject   └───────────────────────────────┬───────────────────────────────────────┘
                                                     │  X-Request-ID / X-Correlation-ID
                                                     ▼
  ┌──────────────────────────── Backend (FastAPI) ───────────────────────────────┐
  │  RequestContextMiddleware   (request id, correlation id, timing)  [exists]    │
  │  exception handlers         (AppError, 422, 500, DB, 3rd-party)   [extend]    │
  │        │                                                                       │
  │        ├──▶ JsonFormatter ──▶ stdout            (source of truth)  [exists]   │
  │        │                        └─▶ Docker log driver / aggregator            │
  │        ├──▶ ErrorSink ──▶ ops.error_log (Postgres)   (dashboard reads this)   │  NEW
  │        └──▶ (optional) ModuleFileHandler ──▶ logs/<source>/<date>/<module>.log│  NEW
  │                                            via QueueHandler, one writer        │
  └───────────────────────────────┬───────────────────────────────────────────────┘
                                   ▼
            Super Admin ▶ GET /api/v1/admin/error-logs  (filter/sort/paginate/export)
                         ▶ Error Monitoring dashboard  (on the new design system)
```

One logger config, one middleware, one sink interface. No module writes its
own logging — they all call the shared `log` helper (§6).

---

## 2. Date-wise & module-wise folder structure (deliverable 4)

Exactly the tree in the brief, produced **lazily** (folder/file created only on
the first error of that date+module — a custom handler that opens the file on
first write, never on startup, so no empty folders):

```
logs/
  backend/2026-12-25/{super_admin,tenant_admin,customer,stylist,booking,
                      authentication,database,system}.error.log
  frontend/2026-12-25/{super_admin,tenant_admin,customer,stylist}.error.log
```

- append-only, never overwritten; UTC in the file, local time in the dashboard
- one line = one JSON object (the §3 schema)
- module derived from the logger name / the `module=` argument
- **optional mirror** only (see §0 decision 2); the Postgres store is primary
- rotation + size cap via `RotatingFileHandler` wrapped behind a `QueueHandler`
  so multiple workers enqueue and **one** listener writes (no corruption)

---

## 3. Structured JSON log schema (deliverable 5)

One schema, both sources. Fields already produced are marked ✓.

```jsonc
{
  "time": "2026-12-25T09:14:03.221Z",   // ✓ UTC
  "level": "ERROR",                      // ✓
  "env": "development",                  // raw APP_ENV (QA/UAT when added)
  "app": "socalled-salon",
  "source": "backend",                   // backend | frontend
  "module": "booking",                   // routed to the file of this name
  "logger": "app.modules.booking",       // ✓
  "message": "Salon booking failed",     // developer-written, SAFE (never str(exc))
  "user_role": "CUSTOMER",
  "user_id": "…",                        // ✓ (access-controlled in the dashboard)
  "tenant_id": "…",                      // ✓ where applicable
  "request_id": "…",                     // ✓
  "correlation_id": "…",                 // NEW (per user operation)
  "method": "POST",                      // ✓
  "route": "/api/v1/book",               // ✓ template, never the raw path
  "status": 500,                         // ✓
  "exception": "IntegrityError",         // ✓ type only
  "file": "app/modules/booking/service.py",
  "func": "create_booking",
  "line": 142,
  "stack": ["file:line func", "…"],      // ✓ frames, no values
  "op_id": "…",                          // optional transaction id
  // frontend-only:
  "component": "BookingWizard", "route_path": "/book/step-2",
  "browser": "Chrome 141", "device": "Android"
}
```

Not stored, ever: passwords, JWTs/refresh tokens, API secrets, payment data,
raw exception strings, request/response bodies. A **masking pass** (§10)
redacts known-sensitive keys before anything is written.

---

## 4. Correlation-ID workflow (deliverable 6)

Half of this exists. Completing it:

1. Frontend generates a **correlation id per user operation** (e.g. "book
   appointment") and sends it as `X-Correlation-ID`; it also sends a fresh
   `X-Request-ID` per HTTP call (or lets the backend mint one).
2. Middleware validates/propagates both (same `[A-Za-z0-9._-]{1,64}` guard the
   request id already uses) and binds them to the log context var.  *(request
   id: exists; correlation id: new)*
3. Both appear in every backend log line for that call.  *(extend `LOG_FIELDS`)*
4. The error envelope already returns `request_id`; add `correlation_id`.
5. Frontend captures both from the `X-Request-ID` response header / the error
   body and attaches them to its own log.
6. Dashboard filters by either id → one user's failed operation lines up across
   frontend, backend and (via the stored row) the DB layer.

---

## 5. Frontend logging architecture (deliverable 3)

New, in `packages/ui/observability/` (shared by web, admin and later mobile):

- **`logger`** — `logger.error({message, module, correlationId, error})`,
  `.warning`, `.info`. Buffers and **POSTs batched** to
  `/api/v1/client-logs` (throttled, delivered via `navigator.sendBeacon` on
  unload). Drops anything matching the sensitive-key list before sending.
- **`AppErrorBoundary`** — wraps each app; logs then renders the existing
  `ErrorNotice`. The current `error.tsx` / `global-error.tsx` call into it.
- **API interceptor** — one wrapper around our fetch helper: on a non-2xx,
  reads `X-Request-ID` + envelope and logs with the correlation id. No new
  library; it's our existing typed fetch plus a `.catch`.
- **window handlers** — `window.onerror`, `unhandledrejection`.
- **route error handlers** — Next's per-segment `error.tsx` already give us
  these; they just need to call `logger`.
- CSP-safe: no inline styles, no third-party script; `connect-src 'self'`
  already allows the POST.

Captured: component crashes, boundary failures, API failures, unhandled JS
errors and promise rejections, form-submit errors, nav/render errors, upload
failures, auth/session errors. Each carries component, route, module,
timestamp, correlation id and (where available) stack.

---

## 6. Centralized logger helper (deliverable 2, backend middleware)

Backend — a thin wrapper over the existing stdlib logger, so call sites read
like the brief and the safe-message rule is enforced in one place:

```python
from app.core.log import log   # NEW wrapper

log.error("Salon booking failed", module="booking",
          correlation_id=cid, exc=exc)     # logs type+stack, NOT str(exc)
log.warning("Subscription is expiring", module="billing")
log.exception("Database operation failed", module="database")
```

`log.*` sets `module`, pulls request/correlation id from the context var,
runs the masking pass, writes to stdout (existing formatter) and hands the
record to the `ErrorSink` (DB) and optional file router. **Exceptions are
never swallowed** — handlers log and re-raise or return the mapped envelope.

Backend exception handlers to add (central, not per-module): SQLAlchemy /
DB-connection, third-party/httpx timeout, file-storage, background-task,
and (when they exist) WebSocket errors — each maps to the right `module` and
to the existing error envelope.

---

## 7. Super Admin error-monitoring module (deliverables 7, 8)

**Backing store — new table `ops.error_log`** (modelled on `audit.events`:
append-only, BRIN on time, RLS). Columns = the §3 schema, plus an
`occurrence` rollup key (hash of module+exception+route+file:line) so repeated
identical errors can be counted, not just listed.

**API (new, Super-Admin-scoped):**
- `GET /api/v1/admin/error-logs` — filter (date range, module, role, tenant,
  user, severity, type, source, correlation id, endpoint), sort, paginate
  (the existing `Page`/cursor), and `?format=csv`/`ndjson` export.
- `GET /api/v1/admin/error-logs/{id}` — full detail: message, stack, request
  details, correlation id, related frontend+backend rows (same correlation
  id), environment, occurrence count, related user/tenant (permission-gated).
- `POST /api/v1/client-logs` — the frontend ingest endpoint; rate-limited,
  size-capped, masks again server-side (never trust the client), and is the
  one place that writes frontend rows.

**Dashboard (frontend, on the S09-01 design system):** total errors today,
errors by module / by role, backend vs frontend split, severity distribution,
daily & monthly trends (the new `chart` primitive), most-frequent errors,
recent critical errors, environment filter — then the filtered table
(`DataTable`) → detail page. Integrates with the **notification system**
(`NOTIFICATION_SYSTEM_PLAN.md`): a new critical error raises a toast + a
notification-centre entry for Super Admins.

**Role-based access (deliverable 9):**
| Role | Access |
|---|---|
| SUPER_ADMIN | platform-wide logs + monitoring |
| TENANT_ADMIN ("Salon Admin") | only rows where `tenant_id` = their tenant, stack traces hidden |
| STYLIST / CUSTOMER | none |

Enforced by RLS on `ops.error_log` **and** at the route, the same
belt-and-braces pattern the rest of the app uses. Ordinary users never see a
stack trace or internal detail — the customer only ever sees the safe
envelope message + a reference id.

---

## 8. Database & infrastructure monitoring (deliverable 7, part)

Classify and log (never per-successful-query in production): connection
failures, query failures, pool exhaustion, transaction rollbacks, migration
failures, storage-access failures, external-service timeouts, and
resource issues where the platform exposes them. Each maps to `module:
"database"` or `"system"`. Successful SQL is **not** logged by default
(SQLAlchemy echo stays off in production).

---

## 9. Security & log management (deliverable 10)

- **Masking** before write: deny-list of keys (`password, token, authorization,
  secret, card, cvv, otp, mfa, …`) redacted to `"***"`; raw exception strings
  dropped (§0.1).
- Stack traces: only in logs/store, never in a customer response; hidden from
  TENANT_ADMIN in the dashboard.
- File permissions `0600`, directory `0700`; files never served over HTTP.
- Rotation + size cap + retention window (configurable; default 90 days in the
  DB, 14 days of files); archival/backup strategy documented.
- Log-injection protection: entries are JSON-encoded (newlines escaped), so a
  crafted message can't forge a line.
- **Audit logging for Super Admin actions** already exists (`audit.events`);
  viewing/exporting logs is itself audited.

---

## 10. Docker persistent storage (deliverable 10)

- stdout stays the source of truth → captured by the Docker log driver
  regardless of volumes.
- `ops.error_log` lives in Postgres → already on a persistent volume, survives
  restarts, safe across workers (DB handles concurrency).
- Optional file mirror → a **named volume** mounted at `/var/log/socalled`,
  `LOG_DIR` configurable; lazy date-folder creation works across restarts
  (checked on each write, not at startup).
- Multiple workers → `QueueHandler` in each worker, one `QueueListener` writer,
  so no file is written by two processes.
- `LOG_BACKEND` env toggles file mirror on/off and will later allow swapping the
  sink for a central store (Loki/ELK) without touching call sites.

---

## 11. Free package & licence assessment (deliverable 11)

| Need | Choice | Licence | New dep? |
|---|---|---|---|
| Backend structured logging | **Python stdlib `logging`** (already in use) | PSF | no |
| JSON formatting | existing `JsonFormatter` | — | no |
| Async file writes | stdlib `QueueHandler`/`QueueListener` | PSF | no |
| DB store | existing SQLAlchemy + Alembic | MIT | no |
| Frontend logging | **custom** (our fetch + boundary) | — | no |
| Dashboard charts | `chart` primitive from S09-01 | — | no |

**Rejected:** `structlog` (fine licence, MIT/Apache-2.0 — *verify at install;
package licences can change*) — not needed, the stdlib formatter already does
the job, and the mandate says avoid duplicate logging stacks. **Sentry** —
the SaaS has a paid tier and usage caps (a recurring cost), and self-hosting it
is heavy infra; excluded under the free/no-recurring-cost rule. **Net new
runtime dependencies: zero.**

---

## 12. Implementation phases & test plan (deliverable 12)

**Phases** (each shippable, behind the existing flags):
1. **Backend core** — `log` wrapper, masking, correlation id, extend
   `LOG_FIELDS`, central exception handlers. *(Vikram)*
2. **`ops.error_log` + ErrorSink** — migration, RLS, the sink. *(Karthik +
   Vikram)*
3. **Admin API** — `GET /admin/error-logs`, detail, `POST /client-logs`.
   *(Vikram)*
4. **Frontend logging** — `packages/ui/observability/`, boundary, interceptor,
   window handlers. *(Priya)*
5. **Dashboard** — the Super Admin screen on the design system. *(Ananya)*
6. **Optional file mirror + Docker volume + rotation.** *(Surya/infra)*
7. **Hardening** — retention, archival, docs.

**Tests** (the brief's 15, mapped): backend exception → sink row + stdout;
frontend crash → ingest row; DB failure classified `database`; auth failure
logged, no secret; booking failure traced by correlation id; upload failure;
WebSocket (when it exists); correlation id spans FE+BE; **lazy date folder
created on first error only**; module separation; **no empty folders** (assert
none created at startup); concurrent errors (queue, no corruption); Docker
restart persists DB rows + volume files; masking redacts a planted secret;
unauthorised access (TENANT_ADMIN can't see another tenant; STYLIST/CUSTOMER
403). Per the standing rule, **the PO runs manual verification**; agents run
their own unit/db tests only.

---

## 13. What I need approved

1. **§0.1** — log a safe developer message + type + stack, **never the raw
   exception string** (keeps the existing data-safety property).
2. **§0.2 / §2 / §11** — **DB-backed store as primary, stdout as source of
   truth, date/module files as an optional mirror** — rather than files as the
   primary store. (My recommendation; say if you want files primary.)
3. New table **`ops.error_log`** and the three new endpoints (§7).
4. **Zero new runtime dependencies**; Sentry and structlog excluded (§11).
5. Map "Salon Admin" → `TENANT_ADMIN`, and log raw `APP_ENV` (no QA/UAT enum
   yet) — or tell me to add QA/UAT now (§0.3).
6. Integrate critical-error alerts with the notification system once that's
   approved.

On approval I'll convert this into a `writing-plans` task doc (TDD,
task-by-task) and slot the seven phases into the sprint board.
