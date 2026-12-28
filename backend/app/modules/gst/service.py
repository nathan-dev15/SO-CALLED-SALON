"""GST codes: the audit trail and the in-use delete guard. Configuration only; nothing is taxed.

Every change is written to the audit log in the same transaction. A duplicate `code` breaks the
unique constraint and is answered 409 by the global integrity-error handler.
"""

from decimal import Decimal
from uuid import UUID

from app.core.errors import AppError
from app.core.schemas import ModuleData, Row
from app.modules.gst import repository
from app.modules.gst.schemas import GstCodePatch, GstCodeValues
from app.modules.identity.actor import Actor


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


def update_code(actor: Actor, code_id: UUID, patch: GstCodePatch) -> ModuleData:
    given = patch.given()
    with actor.db.transaction() as session:
        code = repository.get_code(session, code_id)
        if code is None:
            raise AppError(404)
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
            raise AppError(409, message="This code is used by a category and cannot be deleted")
        # Read before the delete: the audit entry is all that is left of the code.
        removed = {
            "code": code.code, "name": code.name, "rate": str(code.rate),
            "itc_allowed": code.itc_allowed, "used_for": code.used_for, "active": code.active,
        }
        if not repository.delete_code(session, code_id):
            raise AppError(404)
        actor.audit(session, "gst_code.deleted", "gst_code", code_id, changes=removed)
