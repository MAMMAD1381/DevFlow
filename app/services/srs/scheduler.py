"""The scheduler contract.

One method to implement. Everything else in the app depends on this protocol
rather than on SM-2 directly, which is what makes a future FSRS swap a
drop-in rather than a rewrite.
"""

from datetime import datetime
from typing import Protocol, runtime_checkable

from app.services.srs.types import Grade, SrsState


@runtime_checkable
class Scheduler(Protocol):
    """Decides when a card should be seen next."""

    def schedule(
        self,
        current: SrsState,
        grade: Grade,
        reviewed_at: datetime,
    ) -> SrsState:
        """Return the state after reviewing ``current`` and grading it.

        Args:
            current: the card's state before this review.
            grade: how well the learner recalled it.
            reviewed_at: timezone-aware UTC time of the review.

        Returns:
            A new ``SrsState``. Must not mutate ``current``.

        Note:
            The same input must always produce the same output. Do not read the
            clock, call random(), or touch a database -- pass ``reviewed_at``
            in instead, so the scheduler is deterministic and testable.
        """
        ...
