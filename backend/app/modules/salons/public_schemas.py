"""`GET /public/salons`, exactly as the marketplace validates it (Sprint 3 contract).

Every key is always present: `rating` and a missing image are `null`, missing text is `""`,
prices are numbers.
"""

from pydantic import BaseModel


class PublicService(BaseModel):
    id: str
    name: str
    category: str
    price: float
    price_varies: bool
    """Stylists charge differently; `price` is the lowest."""
    minutes: int


class PublicStylist(BaseModel):
    id: str
    name: str
    specialty: str
    bio: str


class PublicSalon(BaseModel):
    """One listed branch of a business."""

    id: str
    name: str
    city: str
    area: str
    address: str
    phone: str
    description: str
    rating: float | None
    logo_url: str | None
    banner_url: str | None
    services: list[PublicService]
    stylists: list[PublicStylist]
