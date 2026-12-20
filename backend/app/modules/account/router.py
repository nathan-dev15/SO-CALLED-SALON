"""`DELETE /api/v1/account`: a customer closes their own account. The id is never a parameter."""

from fastapi import APIRouter, Depends, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.core.permissions import Role
from app.modules.account import service
from app.modules.account.schemas import ConfirmDeletion
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1")


@router.delete(
    "/account",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(allow(Role.CUSTOMER))],
)
def delete_account(body: ConfirmDeletion, actor: Actor = Depends(get_actor)) -> Response:
    service.delete_customer(actor)
    return Response(status_code=204)
