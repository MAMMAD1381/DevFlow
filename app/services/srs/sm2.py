"""SM-2 spaced repetition.

TODO: implement ``Sm2Scheduler.schedule``.

The behaviour you need is specified by ``tests/test_srs.py`` -- start there.
A reference implementation is roughly 40 lines. Notes:

* ``Grade.AGAIN`` is the only failure; ``HARD`` and ``GOOD`` both succeed.
* Start: interval 0, ease 2.5, repetitions 0, phase ``NEW``.
* Success at repetitions 1 -> interval 1 day; at 2 -> 6 days; afterwards
  ``interval * ease_factor``.
* ``AGAIN`` -> repetitions 0, lapses + 1, ease - 0.20 (floor 1.3).
* ``HARD`` -> ease - 0.15.  ``EASY`` -> ease + 0.15, and a longer interval.
* Ease must never drop below 1.3.
* Once ``lapses >= 8`` the card is a leech.
* ``due_at = reviewed_at + timedelta(days=interval_days)``.
* Do not call ``datetime.now()``; use the ``reviewed_at`` argument.
"""

from datetime import datetime, timedelta

from app.services.srs.scheduler import Scheduler
from app.services.srs.types import Grade, Phase, SrsState

INITIAL_EASE = 2.5
MINIMUM_EASE = 1.3
LEECH_THRESHOLD = 8

FIRST_INTERVAL_DAYS = 1.0
SECOND_INTERVAL_DAYS = 6.0


class Sm2Scheduler:
    """The SuperMemo 2 algorithm."""

    def schedule(
        self,
        current: SrsState,
        grade: Grade,
        reviewed_at: datetime,
    ) -> SrsState:
        """Return the state after reviewing ``current`` and grading it."""
        raise NotImplementedError("Implement SM-2 in Sm2Scheduler.schedule")


def _due_at(reviewed_at: datetime, interval_days: float) -> datetime:
    return reviewed_at + timedelta(days=interval_days)


def _next_phase(repetitions: int) -> Phase:
    return Phase.REVIEW if repetitions >= 3 else Phase.LEARNING


# The scheduler must satisfy the protocol the rest of the app depends on.
assert isinstance(Sm2Scheduler(), Scheduler)
