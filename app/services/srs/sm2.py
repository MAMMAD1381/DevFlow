"""SM-2 spaced repetition.

The algorithm, in full:

* A new card has interval 0, ease 2.5, zero repetitions, phase ``NEW``.
* Success at repetitions 1 -> 1 day; at 2 -> 6 days; after that the interval is
  multiplied by the ease factor.
* ``AGAIN`` resets repetitions to 0, counts a lapse, drops ease by 0.20, and
  returns the card to a 1-day interval.
* ``HARD`` and ``GOOD`` are successes. ``HARD`` drops ease by 0.15, ``EASY``
  raises it by 0.15 and adds an extra multiplier on the interval.
* Ease never drops below 1.3.
* Eight lapses makes a card a leech.

The known flaw, kept deliberately: ease is a single number doing two jobs --
current stability and intrinsic difficulty. One ``HARD`` lowers it forever, so a
card you have since learned well can stay stuck at short intervals. That is
"ease hell", and it is why FSRS exists. Fixing it means splitting the two, not
tuning this.
"""

from datetime import datetime, timedelta

from app.services.srs.scheduler import Scheduler
from app.services.srs.types import Grade, Phase, SrsState

INITIAL_EASE = 2.5
MINIMUM_EASE = 1.3
LEECH_THRESHOLD = 8

FIRST_INTERVAL_DAYS = 1.0
SECOND_INTERVAL_DAYS = 6.0

# How far each grade moves the ease factor, applied before the floor clamp.
EASE_DELTA = {
    Grade.AGAIN: -0.20,
    Grade.HARD: -0.15,
    Grade.GOOD: 0.0,
    Grade.EASY: 0.15,
}

# EASY is rewarded twice: the ease bump above, plus this multiplier.
EASY_BONUS = 1.3

# A card must come back tomorrow at the very least, however it was graded.
MINIMUM_INTERVAL_DAYS = 1.0


class Sm2Scheduler:
    """The SuperMemo 2 algorithm."""

    def schedule(
        self,
        current: SrsState,
        grade: Grade,
        reviewed_at: datetime,
    ) -> SrsState:
        """Return the state after reviewing ``current`` and grading it.

        Pure: reads only its arguments, returns a new value, and never touches
        the clock. The same inputs always produce the same output.
        """
        ease = _next_ease(current.ease_factor, grade)
        lapses = current.lapses
        repetitions = current.repetitions

        if grade.is_success:
            repetitions += 1
            interval = _success_interval(
                repetitions=repetitions,
                previous_interval=current.interval_days,
                ease=ease,
                grade=grade,
            )
            phase = _next_phase(repetitions)
        else:
            # A failure forgets the streak but keeps the card's history, so
            # repeated failures accumulate lapses and eventually flag a leech.
            repetitions = 0
            lapses += 1
            interval = MINIMUM_INTERVAL_DAYS
            # A card that had already graduated is relearning, not learning.
            phase = (
                Phase.RELEARNING if current.phase is Phase.REVIEW else Phase.LEARNING
            )

        interval = max(MINIMUM_INTERVAL_DAYS, interval)

        return current.with_(
            interval_days=interval,
            ease_factor=ease,
            repetitions=repetitions,
            lapses=lapses,
            phase=phase,
            due_at=_due_at(reviewed_at, interval),
            last_reviewed_at=reviewed_at,
            is_leech=lapses >= LEECH_THRESHOLD,
        )


def _next_ease(current_ease: float, grade: Grade) -> float:
    """Apply the grade's ease adjustment, then clamp at the floor.

    Clamping in one place rather than at each call site is what guarantees the
    floor holds no matter which path produced the value.
    """
    return max(MINIMUM_EASE, round(current_ease + EASE_DELTA[grade], 4))


def _success_interval(
    *,
    repetitions: int,
    previous_interval: float,
    ease: float,
    grade: Grade,
) -> float:
    """How far out to schedule a card the learner got right.

    The first two intervals are fixed steps rather than multiples. That is
    deliberate: multiplying from zero would keep a brand-new card at zero, and
    jumping straight to ``previous * ease`` would schedule an unproven card
    weeks out.
    """
    if repetitions == 1:
        interval = FIRST_INTERVAL_DAYS
    elif repetitions == 2:
        interval = SECOND_INTERVAL_DAYS
    else:
        interval = previous_interval * ease

    if grade is Grade.EASY:
        interval *= EASY_BONUS

    return interval


def _due_at(reviewed_at: datetime, interval_days: float) -> datetime:
    return reviewed_at + timedelta(days=interval_days)


def _next_phase(repetitions: int) -> Phase:
    return Phase.REVIEW if repetitions >= 3 else Phase.LEARNING


# The scheduler must satisfy the protocol the rest of the app depends on.
assert isinstance(Sm2Scheduler(), Scheduler)
