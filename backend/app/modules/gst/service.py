"""GST codes: the audit trail and the in-use guards. Configuration only; nothing is taxed.

Every change is written to the audit log in the same transaction. A duplicate `code` breaks the
unique constraint and is answered 409 by the global integrity-error handler.
"""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from app.core.errors import AppError
from app.core.schemas import ModuleData, Row
from app.modules.gst import repository
from app.modules.gst.schemas import GstCodePatch, GstCodeValues
from app.modules.identity.actor import Actor

_IN_USE = "This code is used by a category and cannot be deleted"


def _row(code) -> Row:
    return Row(
        id=str(code.id),
        values={
            "code": code.code,
            "name": code.name,
            "description": code.description,
            "rate": str(code.rate),
            "itc_allowed": code.itc_allowed,
            "used_for": code.used_for,
            "active": code.active,
        },
    )


def _logged(values: dict) -> dict:
    return {
        name: (str(value) if isinstance(value, Decimal) else value)
        for name, value in values.items()
    }


def list_codes(
    actor: Actor, used_for: str | None = None, active: bool | None = None
) -> ModuleData:
    with actor.db.transaction() as session:
        rows = [_row(c) for c in repository.list_codes(session, used_for=used_for, active=active)]
    return ModuleData(rows=rows)


def create_code(actor: Actor, values: GstCodeValues) -> dict:
    given = values.given()
    with actor.db.transaction() as session:
        code_id = repository.add_code(session, **given)
        actor.audit(session, "gst_code.created", "gst_code", code_id, changes=_logged(given))
    return {"id": str(code_id)}


def _withdrawn(code, given: dict) -> bool:
    """The edit stops categories from being offered this code: it retires or repurposes it."""
    retired = code.active and given.get("active") is False
    repurposed = code.used_for == "salon_service" and given.get("used_for") == "platform_fee"
    return retired or repurposed


def update_code(actor: Actor, code_id: UUID, patch: GstCodePatch) -> ModuleData:
    given = patch.given()
    with actor.db.transaction() as session:
        code = repository.get_code(session, code_id)
        if code is None:
            raise AppError(404)
        if _withdrawn(code, given) and repository.in_use(session, code_id):
            raise AppError(
                409,
                code="gst_code_in_use",
                message="This code is used by a category and cannot be retired or repurposed",
            )
        if given:
            code = repository.update_code(session, code_id, **given)
            if code is None:
                raise AppError(404)
            actor.audit(session, "gst_code.updated", "gst_code", code_id, changes=_logged(given))
        return ModuleData(rows=[_row(code)])


def delete_code(actor: Actor, code_id: UUID) -> None:
    with actor.db.transaction() as session:
        code = repository.get_code(session, code_id)
        if code is None:
            raise AppError(404)
        if repository.in_use(session, code_id):
            raise AppError(409, message=_IN_USE)
        # Read before the delete: the audit entry is all that is left of the code.
        removed = {
            "code": code.code, "name": code.name, "rate": str(code.rate),
            "itc_allowed": code.itc_allowed, "used_for": code.used_for, "active": code.active,
        }
        try:
            deleted = repository.delete_code(session, code_id)
        except IntegrityError as error:
            # A category took the code after the check above; the foreign key refused the delete.
            if getattr(error.orig, "sqlstate", None) == "23503":
                raise AppError(409, message=_IN_USE) from error
            raise
        if not deleted:
            raise AppError(404)
        actor.audit(session, "gst_code.deleted", "gst_code", code_id, changes=removed)
