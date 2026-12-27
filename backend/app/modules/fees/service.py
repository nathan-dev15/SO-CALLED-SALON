"""The platform fee policy. Configuration only: nothing is charged.

Every change is written to the audit log in the same transaction.
"""

from uuid import UUID

from app.core.errors import AppError
from app.core.schemas import ModuleData, Row
from app.modules.fees import repository
from app.modules.fees.schemas import FeePolicy, SlabPatch, SlabValues
from app.modules.identity.actor import Actor


def _row(slab) -> Row:
    return Row(
        id=str(slab.id),
        values={"from_amount": str(slab.from_amount), "fee": str(slab.fee)},
    )


def policy(actor: Actor) -> FeePolicy:
    with actor.db.transaction() as session:
        waiver = repository.launch_waiver(session)
        if waiver is None:
            raise AppError(404)
        rows = [_row(slab) for slab in repository.list_slabs(session)]
    return FeePolicy(rows=rows, launch_waiver=waiver)


def create_slab(actor: Actor, values: SlabValues) -> dict:
    # A second slab at the same amount breaks the unique constraint, answered as 409.
    with actor.db.transaction() as session:
        slab_id = repository.add_slab(session, from_amount=values.from_amount, fee=values.fee)
        actor.audit(
            session, "fee_slab.created", "fee_slab", slab_id,
            changes={"from_amount": str(values.from_amount), "fee": str(values.fee)},
        )
    return {"id": str(slab_id)}


def patch_slab(actor: Actor, slab_id: UUID, patch: SlabPatch) -> ModuleData:
    given = patch.given()
    with actor.db.transaction() as session:
        slab = repository.get_slab(session, slab_id)
        if slab is None:
            raise AppError(404)
        if given:
            if slab.from_amount == 0 and given.get("from_amount", 0) != 0:
                raise AppError(409, message="The slab that starts at 0 cannot be moved")
            slab = repository.update_slab(session, slab_id, **given)
            if slab is None:
                raise AppError(404)
            actor.audit(
                session, "fee_slab.updated", "fee_slab", slab_id,
                changes={name: str(value) for name, value in given.items()},
            )
        return ModuleData(rows=[_row(slab)])


def delete_slab(actor: Actor, slab_id: UUID) -> None:
    with actor.db.transaction() as session:
        slab = repository.get_slab(session, slab_id)
        if slab is None:
            raise AppError(404)
        if slab.from_amount == 0:
            raise AppError(409, message="The slab that starts at 0 cannot be deleted")
        # Read before the delete: the audit entry is all that is left of the slab.
        removed = {"from_amount": str(slab.from_amount), "fee": str(slab.fee)}
        if not repository.delete_slab(session, slab_id):
            raise AppError(404)
        actor.audit(session, "fee_slab.deleted", "fee_slab", slab_id, changes=removed)


def set_waiver(actor: Actor, on: bool) -> None:
    with actor.db.transaction() as session:
        if not repository.set_launch_waiver(session, on):
            raise AppError(404)
        actor.audit(
            session, "fee_waiver.updated", "fee_settings", None, changes={"launch_waiver": on}
        )
