"""Course content: Course -> Lesson -> Card.

Card is deliberately generic. ``card_type`` plus a JSON ``payload`` means the
same table can hold vocabulary, grammar, cloze, and speaking cards later,
without a schema migration per content type.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import UTCDateTime
from app.database import Base
from app.models.user import utc_now

# JSON on SQLite, JSONB on Postgres. JSONB allows indexing and querying inside
# the payload, which JSON does not.
JsonPayload = JSON().with_variant(JSONB, "postgresql")


class Course(Base):
    """A named body of study, e.g. "General English B1" or "Konkur English"."""

    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # CEFR level, A1 through C2.
    level: Mapped[str] = mapped_column(String(2), nullable=False, default="A1")
    is_published: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utc_now, nullable=False
    )

    lessons: Mapped[list[Lesson]] = relationship(
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="Lesson.position",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Course slug={self.slug!r} level={self.level!r}>"


class Lesson(Base):
    """An ordered group of cards inside a course."""

    __tablename__ = "lessons"
    __table_args__ = (UniqueConstraint("course_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    course: Mapped[Course] = relationship(back_populates="lessons")
    cards: Mapped[list[Card]] = relationship(
        back_populates="lesson",
        cascade="all, delete-orphan",
        order_by="Card.position",
        lazy="selectin",
    )


class Card(Base):
    """One reviewable item.

    ``prompt``/``answer`` cover the common case. Anything structured that does
    not fit those two columns goes in ``payload``, keyed by card_type.
    """

    __tablename__ = "cards"
    __table_args__ = (UniqueConstraint("lesson_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # "vocabulary" | "grammar" | "cloze" | "reading" | "speaking"
    card_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="vocabulary", index=True
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JsonPayload, default=dict, nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utc_now, nullable=False
    )

    lesson: Mapped[Lesson] = relationship(back_populates="cards")

    def __repr__(self) -> str:
        return f"<Card id={self.id} type={self.card_type!r}>"
