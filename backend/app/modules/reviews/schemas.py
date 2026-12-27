"""Review moderation changes the status and nothing else."""

from app.core.schemas import Input
from app.db.models.commercial import ReviewStatus


class ReviewChanges(Input):
    status: ReviewStatus
