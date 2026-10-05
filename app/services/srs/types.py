"""Pure domain types for scheduling.

Deliberately free of SQLAlchemy: the scheduler is plain arithmetic over these
objects, so it can be unit-tested with no database, and swapping SM-2 for FSRS
touches nothing outside ``app/services/srs/``.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum


class Grade(StrEnum):
    """How well the learner recalled the card."""

    AGAIN = "again"  # forgot completely
    HARD = "hard"  # recalled, but struggled
    GOOD = "good"  # recalled correctly
    EASY = "easy"  # instant, effortless

    @property
    def is_success(self) -> bool:
        """Only AGAIN counts as a failure.

        HARD is a success with a cost: the interval grows more slowly.
        Treating it as failure would punish honest reporting and push learners
        to always press GOOD.
        """
        return self is not Grade.AGAIN


class Phase(StrEnum):
    """Where a card sits in the learning lifecycle."""

    NEW = "new"  # never studied
    LEARNING = "learning"  # short intervals, still consolidating
    REVIEW = "review"  # graduated, long intervals
    RELEARNING = "relearning"  # failed after graduating, back to short


@dataclass(frozen=True, slots=True)
class SrsState:
    """A card's scheduling state for one learner.

    Frozen: a scheduler returns a new value rather than mutating in place,
    which keeps "what changed" answerable and the tests trivial.
    """

    interval_days: float = 0.0
    ease_factor: float = 2.5
    repetitions: int = 0
    lapses: int = 0
    phase: Phase = Phase.NEW
    due_at: datetime | None = None
    last_reviewed_at: datetime | None = None
    is_leech: bool = False

    def with_(self, **changes: object) -> SrsState:
        """Return a copy with fields replaced."""
        return replace(self, **changes)  # type: ignore[arg-type]
