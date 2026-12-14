"""`GET /public/salons`, exactly as the marketplace validates it (Sprint 3 contract).

Every key is always present: `rating` is `null`, missing text is `""`, prices are numbers.
"""

from pydantic import BaseModel


class PublicService(BaseModel):
    id: str
    name: str
    category: str
    price: float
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
    services: list[PublicService]
    stylists: list[PublicStylist]
