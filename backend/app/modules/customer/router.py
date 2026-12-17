"""Customer registration and email verification routes (design 7.2 and 8)."""

from fastapi import APIRouter, Depends, Response

from app.api.access import public
from app.api.services import get_caller, get_customer
from app.core.caller import Caller
from app.modules.customer.schemas import (
    Accepted,
    RegisterRequest,
    ResendVerificationRequest,
    VerifyEmailRequest,
)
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


@router.post(
    "/auth/email/verify",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(public)],
)
def verify_email(
    body: VerifyEmailRequest,
    caller: Caller = Depends(get_caller),
    customer: CustomerService = Depends(get_customer),
) -> None:
    customer.verify_email(token=body.token, caller=caller)


@router.post("/auth/email/resend", status_code=202, dependencies=[Depends(public)])
def resend_verification(
    body: ResendVerificationRequest,
    caller: Caller = Depends(get_caller),
    customer: CustomerService = Depends(get_customer),
) -> Accepted:
    customer.resend_verification(email=body.email, caller=caller)
    return Accepted()
