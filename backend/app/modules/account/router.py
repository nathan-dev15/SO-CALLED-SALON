"""Account deletion: a customer, an owner or a stylist closes their own account.

The account is always the session's own; no id is ever a parameter.
"""

from fastapi import APIRouter, Depends, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.api.services import get_limiter
from app.core.permissions import Role
from app.core.rate_limit import RateLimiter
from app.modules.account import service
from app.modules.account.schemas import ConfirmDeletion
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1")


def _only(role: Role):
    return [Depends(allow(role))]


@router.delete(
    "/account", status_code=204, response_class=Response, dependencies=_only(Role.CUSTOMER)
)
def delete_account(
    body: ConfirmDeletion,
    actor: Actor = Depends(get_actor),
    limiter: RateLimiter = Depends(get_limiter),
) -> Response:
    service.confirm_password(actor, limiter, body.password)
    service.delete_customer(actor)
    return Response(status_code=204)


@router.delete(
    "/partner/account",
    status_code=204,
    response_class=Response,
    dependencies=_only(Role.TENANT_ADMIN),
)
def close_salon_account(
    body: ConfirmDeletion,
    actor: Actor = Depends(get_actor),
    limiter: RateLimiter = Depends(get_limiter),
) -> Response:
    service.confirm_password(actor, limiter, body.password)
    service.delete_owner(actor)
    return Response(status_code=204)


@router.delete(
    "/stylist/account",
    status_code=204,
    response_class=Response,
    dependencies=_only(Role.STYLIST),
)
def delete_stylist_account(
    body: ConfirmDeletion,
    actor: Actor = Depends(get_actor),
    limiter: RateLimiter = Depends(get_limiter),
) -> Response:
    service.confirm_password(actor, limiter, body.password)
    service.delete_stylist(actor)
    return Response(status_code=204)
