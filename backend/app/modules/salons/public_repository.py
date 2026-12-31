"""Reads for the marketplace, as `salon_public`.

Row security already hides unapproved, suspended and inactive records; the conditions here
repeat what a column grant allows to repeat. Only granted columns are selected: the public may
not read a tenant's approval or plan, or a stylist's phone or membership.
"""

from collections.abc import Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from app.db.models.catalogue import Category
from app.db.models.salon import (
    Branch,
    Service,
    Stylist,
    StylistBranch,
    StylistServiceExclusion,
    StylistServiceTerms,
    Tenant,
)


def branches(session: Session) -> Sequence[Row]:
    """Active branches with a city, of listed businesses."""
    return session.execute(
        select(
            Branch.id,
            Branch.tenant_id,
            Tenant.name.label("tenant_name"),
            Tenant.address.label("tenant_address"),
            Tenant.phone.label("tenant_phone"),
            Tenant.description.label("tenant_description"),
            Tenant.logo_upload_id,
            Tenant.banner_upload_id,
            Branch.city,
            Branch.area,
            Branch.address,
            Branch.phone,
            Branch.description,
        )
        .join(Tenant, Tenant.id == Branch.tenant_id)
        .where(Branch.active, Branch.city != "")
        .order_by(Tenant.name, Branch.is_primary.desc(), Branch.id)
    ).all()


def _charged(aggregate):
    """`aggregate` of what the active stylists who perform the service charge for it; NULL when
    nobody performs it. Stylists of every branch of the business count."""
    # SELECT 1, not *, and correlated by hand: the public reads only the three key columns of
    # exclusions (no created_at), and Service belongs to the outer query, not this subquery.
    left_out = (
        select(1)
        .select_from(StylistServiceExclusion)
        .where(
            StylistServiceExclusion.tenant_id == Stylist.tenant_id,
            StylistServiceExclusion.stylist_id == Stylist.id,
            StylistServiceExclusion.service_id == Service.id,
        )
        .correlate(Stylist, Service)
        .exists()
    )
    return (
        select(aggregate(func.coalesce(StylistServiceTerms.price, Service.price)))
        .select_from(Stylist)
        .outerjoin(
            StylistServiceTerms,
            (StylistServiceTerms.tenant_id == Stylist.tenant_id)
            & (StylistServiceTerms.stylist_id == Stylist.id)
            & (StylistServiceTerms.service_id == Service.id),
        )
        .where(Stylist.tenant_id == Service.tenant_id, Stylist.active, ~left_out)
        .correlate(Service)
        .scalar_subquery()
    )


def services(session: Session) -> Sequence[Row]:
    """Active services in an active category, each at the lowest price anybody charges."""
    lowest, highest = _charged(func.min), _charged(func.max)
    return session.execute(
        select(
            Service.id,
            Service.tenant_id,
            Service.name,
            Category.name.label("category"),
            func.coalesce(lowest, Service.price).label("price"),
            func.coalesce(lowest != highest, False).label("price_varies"),
            Service.duration_minutes,
        )
        .join(Category, Category.id == Service.category_id)
        .where(Service.active, Category.active)
        .order_by(Service.name, Service.id)
    ).all()


def stylists(session: Session) -> Sequence[Row]:
    """Active stylists, one row for each branch they work at."""
    return session.execute(
        select(
            Stylist.id,
            StylistBranch.branch_id,
            Stylist.display_name,
            Stylist.specialty,
            Stylist.bio,
        )
        .join(
            StylistBranch,
            (StylistBranch.tenant_id == Stylist.tenant_id)
            & (StylistBranch.stylist_id == Stylist.id),
        )
        .where(Stylist.active)
        .order_by(Stylist.display_name, Stylist.id)
    ).all()
