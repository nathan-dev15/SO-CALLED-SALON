"""`GET /public/tenant-categories`: the business types shown on the home page, with no session."""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from app.api.access import public
from app.api.services import get_services
from app.core.errors import AppError
from app.db.roles import DbRole
from app.db.session import Database
from app.modules.tenant_categories import repository
from app.modules.uploads.service import UploadService

SHOWN = 5
CACHE_SECONDS = 60

router = APIRouter(prefix="/public")


class PublicCategory(BaseModel):
    id: str
    name: str
    image_url: str


class PublicCategories(BaseModel):
    items: list[PublicCategory]


class TopCategories:
    def __init__(self, database: Database, uploads: UploadService | None) -> None:
        self._database = database
        self._uploads = uploads

    def read(self) -> PublicCategories:
        """The first five whose picture can be shown; one that cannot is passed over."""
        if self._uploads is None:
            return PublicCategories(items=[])
        with self._database.transaction(DbRole.PUBLIC) as session:
            found = repository.with_images(session)
        items: list[PublicCategory] = []
        for category in found:
            if len(items) == SHOWN:
                break
            url = self._uploads.public_image_url(category.image_upload_id)
            if url:
                items.append(
                    PublicCategory(id=str(category.id), name=category.name, image_url=url)
                )
        return PublicCategories(items=items)


def get_top_categories(request: Request) -> TopCategories:
    services = get_services(request)
    if services is None or services.api is None:
        raise AppError(503)
    uploads = services.uploads
    return TopCategories(services.api, uploads)


@router.get("/tenant-categories", dependencies=[Depends(public)])
def tenant_categories(
    response: Response, top: TopCategories = Depends(get_top_categories)
) -> PublicCategories:
    found = top.read()
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return found
