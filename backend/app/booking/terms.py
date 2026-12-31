"""What a booking costs and takes with one stylist. No database.

A stylist's saved terms for a service replace the service's own price and duration; None
follows the service. Several services add up, and the buffer (minutes kept free after the
appointment) is the longest one, once.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID


class CatalogService(Protocol):
    id: UUID
    name: str
    price: Decimal
    duration_minutes: int


@dataclass(frozen=True)
class Terms:
    price: Decimal | None = None
    duration_minutes: int | None = None
    buffer_minutes: int = 0


@dataclass(frozen=True)
class Item:
    """One service as it is sold: the snapshot a hold keeps."""

    id: UUID  # the service
    name: str
    price: Decimal
    duration_minutes: int


@dataclass(frozen=True)
class Quote:
    items: tuple[Item, ...]
    total: Decimal
    duration_minutes: int
    buffer_minutes: int


def quote(services: Iterable[CatalogService], terms: Mapping[UUID, Terms]) -> Quote:
    """The quote for these services; `terms` are one stylist's, by service id."""
    items = []
    buffer_minutes = 0
    for service in services:
        own = terms.get(service.id, Terms())
        items.append(
            Item(
                service.id,
                service.name,
                service.price if own.price is None else own.price,
                service.duration_minutes if own.duration_minutes is None else own.duration_minutes,
            )
        )
        buffer_minutes = max(buffer_minutes, own.buffer_minutes)
    return Quote(
        items=tuple(items),
        total=sum((item.price for item in items), Decimal(0)),
        duration_minutes=sum(item.duration_minutes for item in items),
        buffer_minutes=buffer_minutes,
    )
