"""Schemas for review sessions: opening one, and grading a card inside one."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.services.srs.types import Grade


class ReviewStartRequest(BaseModel):
    """Open a session against one course."""

    course_id: int = Field(ge=1, description="Course to review")


class CardPrompt(BaseModel):
    """What the learner must answer.

    Deliberately omits ``answer``: the whole point of the loop is that the
    answer is revealed only once the learner has committed to one.
    """

    card_id: int
    lesson_id: int
    card_type: str
    prompt: str
    payload: dict[str, Any]
    #: Which look at this card the session is on, counting retries. 1-based.
    attempt: int
    #: True when the learner has never studied this card before.
    is_new: bool
    #: The card's current phase, or None when it has never been studied.
    phase: str | None


class ReviewSessionResponse(BaseModel):
    """The state of a session just opened.

    ``remaining`` counts every card still owed, *including* the one in
    ``card``, so it reads directly as progress toward zero. A null
    ``review_id`` means nothing was due, so no session was created.
    """

    review_id: int | None
    course_id: int
    card: CardPrompt | None
    remaining: int
    complete: bool
    detail: str | None = None


class AnswerSubmit(BaseModel):
    """Grade the card the session is currently showing."""

    card_id: int = Field(ge=1)
    grade: Grade
    #: How long the learner took. Stored for analytics; never affects scheduling.
    latency_ms: int | None = Field(default=None, ge=0, le=600_000)


class GradedCard(BaseModel):
    """The outcome of the answer just recorded -- the reveal."""

    card_id: int
    grade: Grade
    is_correct: bool
    answer: str
    interval_days: float
    due_at: datetime | None
    phase: str
    #: True when the card will be shown once more before this session ends.
    retry_owed: bool


class GradeResponse(BaseModel):
    review_id: int
    graded: GradedCard
    card: CardPrompt | None
    remaining: int
    complete: bool
    cards_reviewed: int


class ReviewStatusResponse(BaseModel):
    """Where a session stands, so a client can resume after a reload.

    The next ``card`` is derived from the plan plus the answer log, never stored,
    so this is the same reconstruction the grade step performs. A client that
    lost its place -- a refresh, a crash, a second device -- lands on exactly the
    card the learner had left, retries owed and all, because nothing about the
    queue is held in memory to lose.
    """

    review_id: int
    mode: str
    started_at: datetime
    completed_at: datetime | None
    card: CardPrompt | None
    remaining: int
    complete: bool
    cards_reviewed: int
