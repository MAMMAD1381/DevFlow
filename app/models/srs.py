"""Scheduling state: the row a scheduler writes after every review.

One row per (user, card). The scheduler itself is pure and knows nothing about
this table -- it takes and returns :class:`app.services.srs.types.SrsState`, and
this model is the persistence boundary.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import UTCDateTime
from app.database import Base
from app.models.user import utc_now


class CardState(Base):
    """A user's scheduling state for one card."""

    __tablename__ = "card_states"
    __table_args__ = (
        UniqueConstraint("user_id", "card_id"),
        # The single most frequent query in the product: "what is due for this
        # user right now". Without this index it degrades to a full scan of
        # every card state the user has ever touched.
        Index("ix_card_states_user_due", "user_id", "due_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    card_id: Mapped[int] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), nullable=False
    )

    interval_days: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    repetitions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lapses: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # "new" | "learning" | "review" | "relearning"
    phase: Mapped[str] = mapped_column(
        String(16), default="new", nullable=False, index=True
    )

    due_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # A leech has failed so often it is probably not worth reviewing.
    is_leech: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utc_now, nullable=False
    )

    @property
    def is_due(self) -> bool:
        return self.due_at <= utc_now()
