"""Request and response bodies for the uploads API.

The real acceptance rules live in app.core.file_validation; these models only
carry the fields and keep them to sane lengths so a junk request fails fast.
"""

from pydantic import BaseModel, Field


class PresignRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=255)
    size: int = Field(gt=0)


class PresignResponse(BaseModel):
    upload_id: str
    url: str
    fields: dict[str, str]
    key: str


class UploadSummary(BaseModel):
    id: str
    original_name: str
    content_type: str
    size: int
    created_at: str
    # The permanent, unsigned URL. Readable by anyone who has it: see
    # docs/uploads/PUBLIC_FILES.md.
    public_url: str


class UploadList(BaseModel):
    items: list[UploadSummary]


class DownloadResponse(BaseModel):
    url: str
