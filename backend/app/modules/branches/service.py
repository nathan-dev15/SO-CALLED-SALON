"""The owner's Branches screen, and a branch's read-only view of itself.

A branch with a User ID has an account and a `branch` membership. Making it inactive or
deleting it disables the membership, so its sessions stop at once. Deleting is soft: the
row stays for past bookings.
"""

from uuid import UUID

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.permissions import Role
from app.core.schemas import Choice, FilteredList, ModuleData, Row
from app.core.security import BRANCH_PASSWORD_MIN_LENGTH, hash_password
from app.db.roles import DbRole
from app.db.session import advisory_lock, switch_role
from app.modules.branches import repository
from app.modules.branches.schemas import BranchChanges, NewBranch
from app.modules.identity import repository as accounts
from app.modules.identity.actor import Actor
from app.modules.uploads import repository as upload_rows
from app.modules.uploads.service import UploadService

LOGO_MAX_BYTES = 2 * 1024 * 1024
LOGO_TYPES = ("image/jpeg", "image/png")
UNIQUE_VIOLATION = "23505"
_LOGIN_FIELDS = ("login_id", "password")


def _conflict(code: str, message: str) -> AppError:
    return AppError(409, code=code, message=message)


def _login_taken() -> AppError:
    return _conflict("login_id_taken", "This User ID is already taken")


def _refused(code: str, message: str) -> AppError:
    return AppError(422, code=code, message=message)


def _rows(
    session: Session, actor: Actor, found, uploads: UploadService | None
) -> list[Row]:
    counts = repository.stylist_counts(session, actor.tenant_id, [b.id for b in found])
    own = (
        repository.own_login_id(session, actor.principal.user_id)
        if actor.principal.role is Role.BRANCH
        else None
    )
    logos = {b.logo_upload_id for b in found if b.logo_upload_id}
    urls = uploads.public_image_urls(logos) if uploads and logos else {}
    return [
        Row(
            id=str(b.id),
            values={
                "name": b.name,
                "address": b.address,
                "phone": b.phone,
                "city": b.city,
                "area": b.area,
                "state": b.state,
                "postal_code": b.postal_code,
                "description": b.description,
                "status": "active" if b.active else "inactive",
                "login_id": b.login_id or own or "",
                "logo_upload_id": str(b.logo_upload_id or ""),
                "logo_url": urls.get(b.logo_upload_id, ""),
                "stylists": counts.get(b.id, 0),
                "created_at": b.created_at.isoformat(),
                "is_main": b.is_primary,
            },
        )
        for b in found
    ]


def list_branches(
    actor: Actor,
    page: Page,
    uploads: UploadService | None,
    *,
    search: str | None,
    city: str | None,
    status: str | None,
) -> FilteredList:
    filters = {"search": search, "city": city, "status": status}
    with actor.db.transaction() as session:
        found = repository.branches(
            session, actor.tenant_id, limit=page.limit + 1, offset=page.offset, **filters
        )
        total = repository.count(session, actor.tenant_id, **filters)
        everything = repository.count(session, actor.tenant_id)
        cities = repository.cities(session, actor.tenant_id)
        rows = _rows(session, actor, found[: page.limit], uploads)
    return FilteredList(
        rows=rows,
        next_cursor=page.next_cursor(found),
        total=total,
        all_total=everything,
        options={"city": [Choice(value=name, count=number) for name, number in cities]},
    )


def get_branch(actor: Actor, branch_id: UUID, uploads: UploadService | None) -> ModuleData:
    with actor.db.transaction() as session:
        return _one(session, actor, branch_id, uploads)


def _one(
    session: Session, actor: Actor, branch_id: UUID, uploads: UploadService | None
) -> ModuleData:
    found = repository.branch(session, actor.tenant_id, branch_id)
    if found is None:
        raise AppError(404)
    return ModuleData(rows=_rows(session, actor, [found], uploads))


def _refuse_taken_name(
    session: Session, actor: Actor, name: str, *, except_id: UUID | None = None
) -> None:
    same = repository.branches(session, actor.tenant_id, limit=1000, offset=0, search=name)
    if any(b.name.lower() == name.lower() and b.id != except_id for b in same):
        raise _conflict("branch_name_taken", "A branch with this name already exists")


def _refuse_unusable_logo(session: Session, actor: Actor, upload_id: UUID) -> None:
    """One answer for a missing or foreign file, so nothing is learned about another's."""
    own = upload_rows.find_ready(session, {upload_id}, owner_id=actor.principal.user_id)
    if not own or own[0].content_type not in LOGO_TYPES:
        raise _refused("image_not_available", "Choose a JPEG or PNG image you uploaded.")
    if own[0].size > LOGO_MAX_BYTES:
        raise _refused("image_too_large", "The logo must be 2 MB or smaller.")


def _columns(values: dict) -> dict:
    """Request fields as columns of `salon.branches`."""
    columns = {k: v for k, v in values.items() if k not in (*_LOGIN_FIELDS, "status")}
    if "logo_upload_id" in columns:
        stored = columns["logo_upload_id"]
        columns["logo_upload_id"] = UUID(stored) if stored else None
    if "status" in values:
        columns["active"] = values["status"] == "active"
    return columns


def _hash(password: str | None) -> str | None:
    """Outside any transaction: Argon2 is slow on purpose."""
    if password is None:
        return None
    try:
        return hash_password(password, min_length=BRANCH_PASSWORD_MIN_LENGTH)
    except UnicodeEncodeError:
        raise AppError(422) from None


def _create_login(
    session: Session,
    actor: Actor,
    branch_id: UUID,
    *,
    login_id: str,
    password_hash: str,
    name: str,
    active: bool,
) -> None:
    switch_role(session, DbRole.AUTH)
    if accounts.find_branch_account(session, login_id):
        raise _login_taken()
    user_id = accounts.add_branch_account(session, login_id=login_id, name=name)
    accounts.replace_password(session, user_id, password_hash)
    switch_role(session, actor.db.role)
    repository.add_login(session, actor.tenant_id, branch_id, user_id, active=active)
    actor.audit(session, "branch.login_created", "branch", branch_id)


def create_branch(actor: Actor, new: NewBranch, uploads: UploadService | None) -> ModuleData:
    values = new.given()
    login_id, password = values.get("login_id"), values.get("password")
    if (login_id is None) != (password is None):
        raise _refused("login_incomplete", "Give both a User ID and a password.")
    password_hash = _hash(password)
    columns = _columns(values)
    try:
        with actor.db.transaction() as session:
            advisory_lock(session, "catalog", actor.tenant_id)
            _refuse_taken_name(session, actor, new.name)
            first = repository.count(session, actor.tenant_id) == 0
            active = columns.get("active", True)
            if first and not active:
                raise _conflict("main_branch", "Your first branch must be active")
            if columns.get("logo_upload_id"):
                _refuse_unusable_logo(session, actor, columns["logo_upload_id"])
            branch_id = repository.add_branch(
                session, actor.tenant_id, is_primary=first, **columns
            )
            actor.audit(session, "branch.created", "branch", branch_id)
            if login_id:
                _create_login(
                    session,
                    actor,
                    branch_id,
                    login_id=login_id,
                    password_hash=password_hash,
                    name=new.name,
                    active=active,
                )
            return _one(session, actor, branch_id, uploads)
    except IntegrityError as error:
        raise _as_taken(error) from error


def _as_taken(error: IntegrityError) -> Exception:
    """Two salons can ask for one User ID at the same moment; the index settles it."""
    constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    if getattr(error.orig, "sqlstate", None) == UNIQUE_VIOLATION and constraint == (
        "users_login_id_key"
    ):
        return _login_taken()
    return error


def update_branch(
    actor: Actor, branch_id: UUID, changes: BranchChanges, uploads: UploadService | None
) -> ModuleData:
    values = changes.given()
    password_hash = _hash(values.get("password"))
    columns = _columns(values)
    try:
        with actor.db.transaction() as session:
            advisory_lock(session, "catalog", actor.tenant_id)
            stored = repository.branch(session, actor.tenant_id, branch_id)
            if stored is None:
                raise AppError(404)
            if "name" in columns:
                _refuse_taken_name(session, actor, columns["name"], except_id=branch_id)
            if columns.get("active") is False and stored.is_primary:
                raise _conflict("main_branch", "Your main branch cannot be made inactive")
            logo = columns.get("logo_upload_id")
            if logo and logo != stored.logo_upload_id:
                _refuse_unusable_logo(session, actor, logo)
            if columns:
                repository.update_branch(session, actor.tenant_id, branch_id, **columns)
            _update_login(session, actor, stored, values, columns, password_hash)
            if values:
                actor.audit(session, "branch.updated", "branch", branch_id)
            return _one(session, actor, branch_id, uploads)
    except IntegrityError as error:
        raise _as_taken(error) from error


def _update_login(
    session: Session, actor: Actor, stored, values: dict, columns: dict, password_hash
) -> None:
    held = repository.login(session, actor.tenant_id, stored.id)
    login_id = values.get("login_id")
    name = columns.get("name", stored.name)
    active = columns.get("active", stored.active)
    if held is None:
        if login_id is None:
            if password_hash:
                raise _refused("login_id_required", "Give the branch a User ID as well.")
            return
        if password_hash is None:
            raise _refused("password_required", "Set a password for the new User ID.")
        _create_login(
            session,
            actor,
            stored.id,
            login_id=login_id,
            password_hash=password_hash,
            name=name,
            active=active,
        )
        return

    renamed = login_id is not None and login_id != stored.login_id
    switched = active != stored.active
    if switched:
        repository.set_login_status(session, actor.tenant_id, held.id, active=active)
    switch_role(session, DbRole.AUTH)
    if renamed:
        if accounts.find_branch_account(session, login_id):
            raise _login_taken()
        accounts.set_login_id(session, held.user_id, login_id)
    if password_hash:
        accounts.replace_password(session, held.user_id, password_hash)
    if name != stored.name:
        accounts.set_name(session, held.user_id, name)
    if renamed or password_hash or (switched and not active):
        accounts.revoke_all_sessions(session, held.user_id)
    switch_role(session, actor.db.role)
    if password_hash:
        actor.audit(session, "branch.password_reset", "branch", stored.id)


def delete_branch(actor: Actor, branch_id: UUID) -> None:
    with actor.db.transaction() as session:
        advisory_lock(session, "catalog", actor.tenant_id)
        stored = repository.branch(session, actor.tenant_id, branch_id)
        if stored is None:
            raise AppError(404)
        if stored.is_primary:
            raise _conflict("main_branch", "Your main branch cannot be deleted")
        if repository.stylist_counts(session, actor.tenant_id, [branch_id]):
            raise _conflict(
                "branch_has_stylists",
                "Move this branch's stylists to another branch first",
            )
        if repository.upcoming_bookings(session, actor.tenant_id, branch_id):
            raise _conflict(
                "branch_has_bookings", "This branch still has upcoming bookings"
            )
        repository.update_branch(
            session, actor.tenant_id, branch_id, active=False, deleted_at=func.clock_timestamp()
        )
        held = repository.login(session, actor.tenant_id, branch_id)
        if held:
            repository.set_login_status(session, actor.tenant_id, held.id, active=False)
            switch_role(session, DbRole.AUTH)
            accounts.revoke_all_sessions(session, held.user_id)
            switch_role(session, actor.db.role)
        actor.audit(session, "branch.deleted", "branch", branch_id)
