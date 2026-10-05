"""Enrollment: a user's relationship to a course.

Exists so a card the user has never studied still has a notion of "when did
this become available to me". Without it, lazy CardState creation makes every
card in a freshly enrolled course due on day one -- 500 cards at once. The
delay between ``created_at`` and a card becoming due ramps the workload
instead.
"""

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import UTCDateTime
from app.database import Base
from app.models.course import Course
from app.models.user import utc_now


class Enrollment(Base):
    """A user is working through a course."""

    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("user_id", "course_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Days after enrolling before an unseen card becomes due. Staggering this
    # is what stops day one from being the whole course.
    new_card_delay_days: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utc_now, nullable=False
    )

    course: Mapped[Course] = relationship(lazy="selectin")

    @property
    def new_cards_available_at(self) -> datetime:
        """When this user's first never-seen card becomes due."""
        from datetime import timedelta

        return self.created_at + timedelta(days=self.new_card_delay_days)
