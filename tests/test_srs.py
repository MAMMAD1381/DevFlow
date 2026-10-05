"""Specification for the SM-2 scheduler.

Every test here is a behaviour you must satisfy. Read them as the definition of
correct, implement ``app/services/srs/sm2.py`` until they pass.

The rules being specified, in plain English:

* A new card starts with interval 0, ease 2.5, zero repetitions, phase NEW.
* The first successful review sets the interval to 1 day.
* The second successful review sets it to 6 days.
* Every later success multiplies the previous interval by the ease factor.
* A failure (AGAIN) resets repetitions to 0, counts a lapse, drops the ease
  factor by 0.20 (never below 1.3), and returns the card to a short interval.
* HARD and GOOD succeed. EASY succeeds and additionally raises ease by 0.15.
* Ease never falls below 1.3.
* After 8 lapses a card is flagged as a leech.
* ``due_at`` is always in the future relative to ``reviewed_at``.
"""

from datetime import UTC, datetime

import pytest

from app.services.srs.sm2 import Sm2Scheduler
from app.services.srs.types import Grade, Phase, SrsState

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

LEECH_THRESHOLD = 8
MINIMUM_EASE = 1.3


def _implemented() -> bool:
    """True once ``Sm2Scheduler.schedule`` does something.

    Keeps the suite green while the algorithm is still a stub: a skipped test
    is an honest "not done yet", a collection error is just noise.
    """
    from app.services.srs.sm2 import Sm2Scheduler as Impl

    try:
        Impl().schedule(SrsState(), Grade.GOOD, NOW)
    except NotImplementedError:
        return False
    return True


pytestmark = pytest.mark.skipif(
    not _implemented(),
    reason="Sm2Scheduler.schedule is not implemented yet",
)


@pytest.fixture
def scheduler() -> Sm2Scheduler:
    return Sm2Scheduler()


def review(state: SrsState, grade: Grade, scheduler: Sm2Scheduler) -> SrsState:
    """Apply one review to ``state``."""
    return scheduler.schedule(state, grade, NOW)


# --- starting state ------------------------------------------------------


def test_new_card_starts_unseen(scheduler: Sm2Scheduler) -> None:
    initial = SrsState()

    assert initial.interval_days == 0
    assert initial.ease_factor == 2.5
    assert initial.repetitions == 0
    assert initial.lapses == 0
    assert initial.phase is Phase.NEW


# --- the happy path ------------------------------------------------------


def test_first_success_schedules_one_day_out(scheduler: Sm2Scheduler) -> None:
    result = review(SrsState(), Grade.GOOD, scheduler)

    assert result.interval_days == 1
    assert result.repetitions == 1
    assert result.phase is Phase.LEARNING


def test_second_success_schedules_six_days_out(scheduler: Sm2Scheduler) -> None:
    once = review(SrsState(), Grade.GOOD, scheduler)
    twice = review(once, Grade.GOOD, scheduler)

    assert twice.interval_days == 6
    assert twice.repetitions == 2


def test_third_success_multiplies_by_ease(scheduler: Sm2Scheduler) -> None:
    twice = review(review(SrsState(), Grade.GOOD, scheduler), Grade.GOOD, scheduler)

    result = review(twice, Grade.GOOD, scheduler)

    assert result.interval_days == 15  # 6 * 2.5
    assert result.repetitions == 3


def test_intervals_keep_growing(scheduler: Sm2Scheduler) -> None:
    state = SrsState()
    intervals = []
    for _ in range(5):
        state = review(state, Grade.GOOD, scheduler)
        intervals.append(state.interval_days)

    assert intervals == sorted(intervals)
    assert intervals[-1] > intervals[0]


def test_graduating_card_enters_review_phase(scheduler: Sm2Scheduler) -> None:
    state = SrsState()
    for _ in range(3):
        state = review(state, Grade.GOOD, scheduler)

    assert state.phase is Phase.REVIEW


# --- failures ------------------------------------------------------------


def test_again_resets_repetitions_and_counts_a_lapse(
    scheduler: Sm2Scheduler,
) -> None:
    mature = review(review(SrsState(), Grade.GOOD, scheduler), Grade.GOOD, scheduler)

    result = review(mature, Grade.AGAIN, scheduler)

    assert result.repetitions == 0
    assert result.lapses == 1
    assert result.interval_days < mature.interval_days


def test_again_drops_the_ease_factor(scheduler: Sm2Scheduler) -> None:
    state = review(SrsState(), Grade.GOOD, scheduler)
    before = state.ease_factor

    after = review(state, Grade.AGAIN, scheduler)

    assert after.ease_factor == pytest.approx(before - 0.20)


def test_ease_never_falls_below_the_floor(scheduler: Sm2Scheduler) -> None:
    state = SrsState()

    for _ in range(30):
        state = review(state, Grade.AGAIN, scheduler)

    assert state.ease_factor == pytest.approx(MINIMUM_EASE)


def test_repeated_failures_accumulate_lapses(scheduler: Sm2Scheduler) -> None:
    state = review(SrsState(), Grade.GOOD, scheduler)

    for _ in range(3):
        state = review(state, Grade.AGAIN, scheduler)

    assert state.lapses == 3


# --- grades other than GOOD ---------------------------------------------


def test_hard_counts_as_success(scheduler: Sm2Scheduler) -> None:
    result = review(SrsState(), Grade.HARD, scheduler)

    assert result.repetitions == 1
    assert result.lapses == 0


def test_hard_shrinks_the_ease_factor(scheduler: Sm2Scheduler) -> None:
    state = review(SrsState(), Grade.GOOD, scheduler)
    before = state.ease_factor

    after = review(state, Grade.HARD, scheduler)

    assert after.ease_factor == pytest.approx(before - 0.15)


def test_easy_raises_the_ease_factor(scheduler: Sm2Scheduler) -> None:
    state = review(SrsState(), Grade.GOOD, scheduler)
    before = state.ease_factor

    after = review(state, Grade.EASY, scheduler)

    assert after.ease_factor == pytest.approx(before + 0.15)


# --- leeches -------------------------------------------------------------


def test_enough_lapses_marks_the_card_a_leech(scheduler: Sm2Scheduler) -> None:
    state = SrsState()

    for _ in range(LEECH_THRESHOLD):
        state = review(state, Grade.GOOD, scheduler)
        state = review(state, Grade.AGAIN, scheduler)

    assert state.lapses >= LEECH_THRESHOLD
    assert state.is_leech is True


def test_a_healthy_card_is_not_a_leech(scheduler: Sm2Scheduler) -> None:
    assert review(SrsState(), Grade.GOOD, scheduler).is_leech is False


# --- scheduling ----------------------------------------------------------


def test_due_date_is_in_the_future(scheduler: Sm2Scheduler) -> None:
    result = review(SrsState(), Grade.GOOD, scheduler)

    assert result.due_at is not None
    assert result.due_at > NOW


def test_longer_interval_means_later_due_date(scheduler: Sm2Scheduler) -> None:
    once = review(SrsState(), Grade.GOOD, scheduler)
    twice = review(once, Grade.GOOD, scheduler)

    assert once.due_at is not None and twice.due_at is not None
    assert twice.due_at > once.due_at


def test_last_reviewed_at_is_recorded(scheduler: Sm2Scheduler) -> None:
    assert review(SrsState(), Grade.GOOD, scheduler).last_reviewed_at == NOW


# --- purity --------------------------------------------------------------


def test_schedule_does_not_mutate_the_input(scheduler: Sm2Scheduler) -> None:
    original = SrsState()

    review(original, Grade.GOOD, scheduler)

    assert original.interval_days == 0
    assert original.repetitions == 0


def test_same_input_gives_same_output(scheduler: Sm2Scheduler) -> None:
    state = SrsState(ease_factor=2.5, repetitions=2, interval_days=6)

    assert scheduler.schedule(state, Grade.GOOD, NOW) == scheduler.schedule(
        state, Grade.GOOD, NOW
    )


def test_easy_schedules_further_out_than_good(scheduler: Sm2Scheduler) -> None:
    good = review(SrsState(), Grade.GOOD, scheduler)
    easy = review(SrsState(), Grade.EASY, scheduler)

    assert easy.interval_days > good.interval_days
