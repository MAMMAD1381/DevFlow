from datetime import UTC, datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="user", server_default="user")
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(11), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)

    words: Mapped[list["Word"]] = relationship(back_populates="user", passive_deletes=True)  # noqa: UP037, F821
    reviews: Mapped[list["WordReview"]] = relationship(back_populates="user", passive_deletes=True)  # noqa: UP037, F821
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(back_populates="user", passive_deletes=True)  # noqa: UP037, F821
