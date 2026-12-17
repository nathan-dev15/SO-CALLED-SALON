"""`POST /api/v1/customer/register` (design 7.2)."""

from fastapi import APIRouter, Depends, Response

from app.api.access import public
from app.api.services import get_caller, get_customer
from app.core.caller import Caller
from app.modules.customer.schemas import Accepted, RegisterRequest
from app.modules.customer.service import CustomerService

router = APIRouter(prefix="/api/v1")


@router.post("/customer/register", status_code=202, dependencies=[Depends(public)])
def register(
    body: RegisterRequest,
    caller: Caller = Depends(get_caller),
    customer: CustomerService = Depends(get_customer),
) -> Accepted:
    customer.register(
        email=body.email,
        name=body.name,
        phone=body.phone,
        password=body.password,
        caller=caller,
    )
    return Accepted()
