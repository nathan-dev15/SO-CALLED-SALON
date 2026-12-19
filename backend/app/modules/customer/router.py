"""Customer registration, email verification and profile routes (design 7.2 and 8)."""

from fastapi import APIRouter, Depends, Response

from app.api.access import allow, public
from app.api.services import get_caller, get_customer
from app.core.caller import Caller
from app.core.permissions import Role
from app.modules.customer.schemas import (
    Accepted,
    Profile,
    ProfileUpdateRequest,
    RegisterRequest,
    ResendVerificationRequest,
    VerifyEmailRequest,
)
from app.modules.customer.service import CustomerService
from app.modules.identity.principal import Principal

router = APIRouter(prefix="/api/v1")

_customer_access = allow(Role.CUSTOMER)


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


@router.get("/customer/profile", dependencies=[Depends(_customer_access)])
def profile(
    principal: Principal = Depends(_customer_access),
    customer: CustomerService = Depends(get_customer),
) -> Profile:
    return customer.get_profile(principal)


@router.patch("/customer/profile", dependencies=[Depends(_customer_access)])
def update_profile(
    body: ProfileUpdateRequest,
    principal: Principal = Depends(_customer_access),
    customer: CustomerService = Depends(get_customer),
) -> Profile:
    return customer.update_profile(principal, name=body.name, email=body.email, phone=body.phone)
