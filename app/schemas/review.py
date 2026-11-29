from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.review.scheduler import Rating


class ReviewCreate(BaseModel):
    rating: Rating


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    word_id: int
    rating: Rating
    new_interval_days: int
    next_review_at: datetime | None


class ReviewHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    word_id: int
    rating: Rating
    interval_before: int
    interval_after: int
    reviewed_at: datetime


class ReviewHistoryPaginatedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    items: list[ReviewHistoryResponse]
    total: int
    offset: int
    limit: int
