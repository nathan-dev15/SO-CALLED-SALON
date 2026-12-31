"""Super Admin management: users, audit trail, reports, settings and the salon status (D-021)."""

import csv
import io
import json
from datetime import date, datetime
from uuid import UUID

from app.booking.slots import INDIA  # one definition of India time for the whole product
from app.core.errors import AppError
from app.core.facets import tally
from app.core.paging import Page
from app.core.permissions import Role
from app.core.schemas import FilteredList, ModuleData, Row
from app.db.models.identity import UserStatus
from app.db.models.messaging import EmailKind
from app.db.outbox import enqueue_email
from app.db.session import advisory_lock
from app.modules.admin import repository
from app.modules.admin.schemas import (
    NO_RANGE,
    CategoryChanges,
    DateRange,
    NewCategory,
    StatusChanged,
)
from app.modules.gst import repository as gst
from app.modules.identity.actor import Actor

REPORT_DAYS = 30  # the span the reports screen shows when it asks for no range

# A salon's status is derived from the stored columns; only these moves are allowed.
_TRANSITIONS = frozenset(
    {
        ("pending", "active"),
        ("pending", "rejected"),
        ("active", "suspended"),
        ("suspended", "active"),
    }
)


def list_users(
    actor: Actor,
    page: Page,
    filters: repository.UserFilters = repository.ALL_USERS,
    sort: str = "recent",
    desc: bool = False,
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.users(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.user_counts(session, filters)
    total, options = tally(
        groups,
        {"role": filters.role, "status": filters.status},
        {
            "role": [role.value for role in Role if role is not Role.BRANCH],
            "status": [s.value for s in UserStatus],
        },
    )
    rows = [
        Row(
            id=str(u.id),
            values={
                "name": u.name,
                "email": u.email or "",
                "role": u.role,
                "status": u.status,
                "created_at": u.created_at.isoformat(),
            },
        )
        for u in found[: page.limit]
    ]
    return FilteredList(
        rows=rows,
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def _changes(event) -> str:
    """The stored JSONB payload as compact JSON text. `ModuleData` values are not objects."""
    payload = getattr(event, "changes", None)
    if not payload:
        return ""
    return json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str)


def list_audit(
    actor: Actor,
    page: Page,
    *,
    action: str | None = None,
    who: str | None = None,
    when: DateRange = NO_RANGE,
    salon_id: UUID | None = None,
) -> ModuleData:
    filters = {
        "action": action,
        "actor": who,
        "since": when.since,
        "until": when.until,
        "salon_id": salon_id,
    }
    with actor.db.transaction() as session:
        found = repository.audit_events(
            session, limit=page.limit + 1, offset=page.offset, **filters
        )
        total = repository.audit_count(session, **filters)
    rows = [
        Row(
            id=str(e.id),
            values={
                "actor": e.actor_name or e.actor_role or "system",
                "action": e.action,
                "target": f"{e.entity_type} {e.entity_id}" if e.entity_id else e.entity_type,
                "created_at": e.occurred_at.isoformat(),
                "changes": _changes(e),
            },
        )
        for e in found[: page.limit]
    ]
    return ModuleData(rows=rows, next_cursor=page.next_cursor(found), total=total)


def india_today() -> date:
    return datetime.now(tz=INDIA).date()


def _report_rows(actor: Actor, when: DateRange) -> tuple[date, date, list]:
    since, until = when.days(REPORT_DAYS, today=india_today())
    with actor.db.transaction() as session:
        return since, until, list(repository.daily_report(session, from_day=since, to_day=until))


def report(actor: Actor, when: DateRange = NO_RANGE) -> ModuleData:
    _, _, found = _report_rows(actor, when)
    return ModuleData(
        rows=[
            Row(
                id=str(r.period),
                values={
                    "period": str(r.period),
                    "revenue": f"{r.revenue:.2f}",
                    "bookings": int(r.bookings),
                    "new_salons": int(r.new_salons),
                },
            )
            for r in found
        ]
    )


REPORT_COLUMNS = ("period", "revenue", "bookings", "new_salons")


def report_csv(actor: Actor, when: DateRange = NO_RANGE) -> tuple[str, str]:
    """The same rows as `report`, as CSV text, with the filename to offer it under."""
    since, until, found = _report_rows(actor, when)
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n")  # RFC 4180
    writer.writerow(REPORT_COLUMNS)
    for r in found:
        writer.writerow([str(r.period), f"{r.revenue:.2f}", int(r.bookings), int(r.new_salons)])
    return out.getvalue(), f"reports-{since}-to-{until}.csv"


def _settings_data(stored) -> ModuleData:
    """`updated_at` is the column as stored. No trigger and no grant keep it current: see
    docs/API_CONTRACT.md. It is sent so the screen can show when the row was last written."""
    return ModuleData(
        rows=[
            Row(
                id="platform",
                values={
                    "booking_hold_minutes": stored.hold_minutes,
                    "max_sessions": stored.max_sessions,
                    "home_snow_enabled": bool(stored.home_snow_enabled),
                    "home_theme_accent": stored.home_theme_accent,
                    "home_hero_style": stored.home_hero_style,
                    # The upload id as a string, or "" when no banner is set.
                    "home_promo_banner_upload_id": str(stored.home_promo_banner_upload_id or ""),
                    "updated_at": stored.updated_at.isoformat(),
                },
            )
        ]
    )


def read_settings(actor: Actor) -> ModuleData:
    with actor.db.transaction() as session:
        stored = repository.settings(session)
    if stored is None:
        raise AppError(404)
    return _settings_data(stored)


def _as_column(name: str, value):
    """Map a settings screen field to its stored column and value.

    `booking_hold_minutes` is the screen name for `hold_minutes`; the promo banner comes in as
    a UUID string or "" (clear) and is stored as a UUID or NULL. Everything else is 1:1.
    """
    if name == "booking_hold_minutes":
        return "hold_minutes", value
    if name == "home_promo_banner_upload_id":
        return name, (None if value == "" else UUID(value))
    return name, value


def update_settings(actor: Actor, changes: dict) -> ModuleData:
    columns = dict(_as_column(name, value) for name, value in changes.items())
    banner = columns.get("home_promo_banner_upload_id")
    with actor.db.transaction() as session:
        # The banner is shown to everyone, so another account's file must never be chosen.
        if banner is not None and not repository.is_platform_image(session, banner):
            raise AppError(
                422,
                code="invalid_banner",
                message="The banner must be an image uploaded by a Super Admin.",
            )
        stored = repository.change_settings(session, **columns)
        if stored is None:
            raise AppError(404)
        if changes:
            actor.audit(session, "settings.updated", "settings", None, changes=changes)
        return _settings_data(stored)


def _state(found) -> str:
    # A closed salon has no way back: it is in no transition below.
    if getattr(found, "closed_at", None) is not None:
        return "closed"
    if found.rejected_at is not None:
        return "rejected"
    if found.subscription_status == "suspended":
        return "suspended"
    return "active" if found.approved_at is not None else "pending"


def change_tenant_status(actor: Actor, tenant_id: UUID, status: str) -> StatusChanged:
    with actor.db.transaction() as session:
        advisory_lock(session, "catalog", tenant_id)
        found = repository.tenant_state(session, tenant_id)
        if found is None:
            raise AppError(404)
        before = _state(found)
        if (before, status) not in _TRANSITIONS:
            raise AppError(422, message=f"A salon that is {before} cannot become {status}")
        if status == "rejected":
            repository.reject_tenant(session, tenant_id)
            # The salon id is the event id, so a repeat of this step cannot send it twice.
            for owner_id in repository.owner_user_ids(session, tenant_id):
                enqueue_email(
                    session,
                    kind=EmailKind.SALON_REJECTED,
                    event_id=tenant_id,
                    user_id=owner_id,
                    tenant_id=tenant_id,
                )
        elif before == "pending":
            repository.approve_tenant(session, tenant_id)
            for owner_id in repository.owner_user_ids(session, tenant_id):
                enqueue_email(
                    session,
                    kind=EmailKind.SALON_APPROVED,
                    event_id=tenant_id,
                    user_id=owner_id,
                    tenant_id=tenant_id,
                )
        elif status == "suspended":
            repository.set_subscription_status(session, tenant_id, "suspended")
        else:
            reinstated = "active" if found.plan_id is not None else "trial"
            repository.set_subscription_status(session, tenant_id, reinstated)
        actor.audit(
            session,
            "tenant.status_changed",
            "tenant",
            tenant_id,
            tenant_id=tenant_id,
            changes={"from": before, "to": status},
        )
    return StatusChanged(status=status)


# ── Global categories ─────────────────────────────────────────────────────


def _category_row(found) -> Row:
    return Row(
        id=str(found.id),
        values={
            "name": found.name,
            "description": found.description,
            "active": bool(found.active),
            "created_at": found.created_at.isoformat(),
            # The six-digit GST code attached to it, or "" when none is set.
            "gst_code": found.gst_code or "",
            # How many services are filed under it: retiring one with services still on it
            # hides it from the owner screens but changes nothing already booked.
            "services": int(found.services or 0),
        },
    )


def _resolved_gst_code(session, value: str | None) -> UUID | None:
    """`""`/`None` clears the code to NULL; otherwise the code must exist, be active and be
    a `salon_service` code — anything else is refused."""
    if not value:
        return None
    code_id = UUID(value)
    code = gst.get_code(session, code_id)
    if code is None or not code.active or code.used_for != "salon_service":
        raise AppError(422, message="Unknown or ineligible GST code")
    return code_id


def list_categories(
    actor: Actor,
    page: Page,
    filters: repository.CategoryFilters = repository.ALL_CATEGORIES,
    sort: str = "name",
    desc: bool = False,
) -> FilteredList:
    """Retired categories are listed too, each with its `active` flag."""
    with actor.db.transaction() as session:
        found = repository.categories(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.category_counts(session, filters)
    total, options = tally(
        groups,
        {"status": filters.status, "usage": filters.usage},
        {"status": ("active", "retired"), "usage": ("used", "unused")},
    )
    return FilteredList(
        rows=[_category_row(c) for c in found[: page.limit]],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def create_category(actor: Actor, new: NewCategory) -> ModuleData:
    with actor.db.transaction() as session:
        if repository.category_name_taken(session, new.name):
            raise AppError(409, message="A category of that name already exists")
        gst_code_id = _resolved_gst_code(session, new.gst_code_id)
        category_id = repository.add_category(
            session, name=new.name, description=new.description, gst_code_id=gst_code_id
        )
        actor.audit(session, "category.created", "category", category_id)
        return ModuleData(rows=[_category_row(repository.category(session, category_id))])


def update_category(actor: Actor, category_id: UUID, changes: CategoryChanges) -> ModuleData:
    """`active: false` retires a category. Nothing is ever deleted: services point at it."""
    values = changes.given()
    with actor.db.transaction() as session:
        stored = repository.category(session, category_id)
        if stored is None:
            raise AppError(404)
        if "name" in values and repository.category_name_taken(
            session, values["name"], except_id=category_id
        ):
            raise AppError(409, message="A category of that name already exists")
        if "gst_code_id" in values:
            values["gst_code_id"] = _resolved_gst_code(session, values["gst_code_id"])
        if not values:
            return ModuleData(rows=[_category_row(stored)])
        changed = repository.update_category(session, category_id, **values)
        logged = {k: str(v) if isinstance(v, UUID) else v for k, v in values.items()}
        actor.audit(session, "category.updated", "category", category_id, changes=logged)
        return ModuleData(rows=[_category_row(changed)])


# ── Read-only platform lists ──────────────────────────────────────────────


def list_stylists(
    actor: Actor,
    page: Page,
    filters: repository.StylistFilters = repository.ALL_STYLISTS,
    sort: str = "recent",
    desc: bool = False,
) -> FilteredList:
    with actor.db.transaction() as session:
        found = repository.stylists(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            filters=filters,
            sort=sort,
            desc=desc,
        )
        all_total, groups = repository.stylist_counts(session, filters)
    salons = sorted({salon for _, salon, _ in groups if salon}, key=str.lower)
    total, options = tally(
        groups,
        {"status": filters.status, "salon": filters.salon},
        {"status": ("active", "inactive"), "salon": salons},
    )
    return FilteredList(
        rows=[
            Row(
                id=str(s.id),
                values={
                    "name": s.display_name,
                    "salon_name": s.salon_name or "",
                    "branch_count": int(s.branch_count or 0),
                    "active": bool(s.active),
                    "created_at": s.created_at.isoformat(),
                },
            )
            for s in found[: page.limit]
        ],
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=all_total,
        options=options,
    )


def list_appointments(
    actor: Actor,
    page: Page,
    *,
    when: DateRange = NO_RANGE,
    salon_id: UUID | None = None,
    status: str | None = None,
) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.appointments(
            session,
            limit=page.limit + 1,
            offset=page.offset,
            since=when.since,
            until=when.until,
            salon_id=salon_id,
            status=status,
        )
    return ModuleData(
        rows=[
            Row(
                id=str(a.id),
                values={
                    # India time, like every other time this product shows.
                    "starts_at": a.starts_at.astimezone(INDIA).isoformat(),
                    "salon_name": a.salon_name or "",
                    "stylist_name": a.stylist_name or "",
                    "customer_name": a.customer_name or "",
                    "services": a.services or "",
                    "total": f"{a.total:.2f}",
                    "status": a.status,
                },
            )
            for a in found[: page.limit]
        ],
        next_cursor=page.next_cursor(found),
    )


def list_files(actor: Actor, page: Page, user_id: UUID | None = None) -> ModuleData:
    """Read only. A take-down must delete the S3 object as well as the row: a finished object
    is anonymously readable (docs/uploads/PUBLIC_FILES.md), so dropping the row hides nothing.

    `user_id` narrows the list to one account's files, filtered in the query so paging holds."""
    with actor.db.transaction() as session:
        found = repository.uploads(
            session, limit=page.limit + 1, offset=page.offset, user_id=user_id
        )
    return ModuleData(
        rows=[
            Row(
                id=str(f.id),
                values={
                    "owner_name": f.owner_name or "",
                    "owner_email": f.owner_email or "",
                    "original_name": f.original_name,
                    "size": int(f.size),
                    "status": f.status,
                    "created_at": f.created_at.isoformat(),
                    "key": f.s3_key,
                },
            )
            for f in found[: page.limit]
        ],
        next_cursor=page.next_cursor(found),
    )


def list_sessions(actor: Actor, page: Page, user_id: UUID | None = None) -> ModuleData:
    """No token hash leaves the database: `repository.login_sessions` never selects it.

    `user_id` narrows the list to one account's sessions, filtered in the query so paging holds."""
    with actor.db.transaction() as session:
        found = repository.login_sessions(
            session, limit=page.limit + 1, offset=page.offset, user_id=user_id
        )
    return ModuleData(
        rows=[
            Row(
                id=str(s.id),
                values={
                    "account_name": s.account_name or "",
                    "account_email": s.account_email or "",
                    "role": s.role,
                    "audience": s.audience,
                    "started_at": s.created_at.isoformat(),
                    "expires_at": s.expires_at.isoformat(),
                    "revoked": s.revoked_at is not None,
                },
            )
            for s in found[: page.limit]
        ],
        next_cursor=page.next_cursor(found),
    )
