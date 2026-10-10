"""Review sessions and their append-only event log.

``ReviewEvent`` is never updated or deleted. It is the raw fact stream that
Phase 4 analytics read from, so keeping it append-only means history can be
rebuilt even if aggregate tables drift.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import UTCDateTime
from app.database import Base
from app.models.user import utc_now

JsonPayload = JSON().with_variant(JSONB, "postgresql")


class Review(Base):
    """One sitting of study: a batch of cards reviewed in order."""

    __tablename__ = "reviews"
    __table_args__ = (Index("ix_reviews_user_started", "user_id", "started_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # "review" | "learn" | "quiz"
    mode: Mapped[str] = mapped_column(String(16), default="review", nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utc_now, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cards_reviewed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Why the session ended early, if it did: "user_quit", "time_up".
    ended_reason: Mapped[str | None] = mapped_column(String(32))

    # The plan, written once when the session opens and never updated.
    # Retries are deliberately NOT appended here -- they live in the event log,
    # so the snapshot stays a record of intent while the log stays a record of
    # what happened. Two sources of truth for one fact eventually disagree.
    #
    # A card may appear more than once in the events but at most once here.
    queue_snapshot: Mapped[list[int]] = mapped_column(
        JsonPayload, default=list, nullable=False
    )

    events: Mapped[list[ReviewEvent]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        # Id, not the timestamp: the log is append-only, so the autoincrement
        # order *is* the order answers were recorded, with no clock ties to
        # break. That is exactly the order the queue rebuild reads in.
        order_by="ReviewEvent.id",
        lazy="selectin",
    )


class ReviewEvent(Base):
    """A single graded answer. Append-only."""

    __tablename__ = "review_events"
    __table_args__ = (
        # The analytics query is almost always "this user's events in a window".
        Index("ix_review_events_user_time", "user_id", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[int | None] = mapped_column(
        ForeignKey("reviews.id", ondelete="CASCADE")
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    card_id: Mapped[int] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # "again" | "hard" | "good" | "easy"
    grade: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)

    # The scheduler's output, stored so history can be recomputed if the
    # algorithm changes.
    interval_before_days: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False
    )
    interval_after_days: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False
    )
    ease_before: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    ease_after: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)

    latency_ms: Mapped[int | None] = mapped_column(Integer)

    # True when this answer queued the card to come back once before the session
    # ends. Deriving the remaining queue from the log needs this: a card is
    # "owed" one more look when it appears in the snapshot plus one extra per
    # retry_owed event, and it is finished when it has been answered that many
    # times.
    retry_owed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    payload: Mapped[dict[str, Any]] = mapped_column(
        JsonPayload, default=dict, nullable=False
    )
    occurred_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utc_now, nullable=False
    )

    review: Mapped[Review | None] = relationship(back_populates="events")
