"""Specification for the review queue and retry policy.

The policy under test: a card earns at most one extra look per session, and
only when it is in the learning phase. New cards never retry. Cards that had
graduated and then failed never retry.
"""

from app.services.srs.queue import (
    MAX_ATTEMPTS_PER_SESSION,
    QueueCard,
    ReviewQueue,
    grants_retry,
)
from app.services.srs.types import Grade, Phase


def learning(card_id: int = 1) -> QueueCard:
    return QueueCard(card_id=card_id, phase=Phase.LEARNING)


def graduated(card_id: int = 1) -> QueueCard:
    return QueueCard(card_id=card_id, phase=Phase.REVIEW)


def new(card_id: int = 1) -> QueueCard:
    return QueueCard(card_id=card_id, is_new=True)


def grant(
    *,
    is_new: bool = False,
    phase: Phase | None = Phase.LEARNING,
    attempts: int = 1,
    grade: Grade = Grade.AGAIN,
) -> bool:
    """One answer, defaulted to a first-time learning-phase failure."""
    return grants_retry(
        is_new=is_new,
        phase=phase,
        attempts=attempts,
        grade=grade,
    )


# --- building ------------------------------------------------------------


def test_empty_queue_is_finished() -> None:
    assert ReviewQueue().is_finished() is True


def test_cards_are_shown_in_order() -> None:
    queue = ReviewQueue(cards=[learning(1), learning(2), learning(3)])

    assert [c.card_id for c in queue.remaining()] == [1, 2, 3]


def test_length_counts_the_whole_queue() -> None:
    assert len(ReviewQueue(cards=[learning(1), learning(2)])) == 2


# --- retry eligibility ---------------------------------------------------


def test_learning_failure_may_retry() -> None:
    assert grant() is True


def test_relearning_failure_may_not_retry() -> None:
    assert grant(phase=Phase.RELEARNING) is False


def test_graduated_failure_may_not_retry() -> None:
    """The interval was too aggressive, so it gets shortened tomorrow -- not
    re-tested thirty seconds later, where a lucky guess would lengthen it."""
    assert grant(phase=Phase.REVIEW) is False


def test_new_card_failure_may_not_retry() -> None:
    """There is no earlier grade to override for a card never studied."""
    assert grant(is_new=True, phase=None) is False


def test_card_at_the_attempt_cap_may_not_retry() -> None:
    assert grant(attempts=MAX_ATTEMPTS_PER_SESSION) is False


def test_a_correct_answer_never_earns_a_retry() -> None:
    """Only AGAIN earns a retry: re-showing a success measures nothing."""
    assert grant(grade=Grade.HARD) is False
    assert grant(grade=Grade.GOOD) is False
    assert grant(grade=Grade.EASY) is False


# --- completing a card ---------------------------------------------------


def test_success_consumes_its_turn() -> None:
    queue = ReviewQueue(cards=[learning(1)])

    queue.complete(1, Grade.GOOD)

    assert queue.remaining() == []
    assert queue.is_finished() is True
    # No phantom copy appended: a success owes the card nothing further.
    assert len(queue.cards) == 1


def test_learning_failure_is_requeued_once() -> None:
    queue = ReviewQueue(cards=[learning(1)])

    queue.complete(1, Grade.AGAIN)

    # Two entries: the original attempt plus one retry.
    assert len(queue.cards) == 2
    assert queue.cards[1].attempts == 1


def test_relearning_failure_is_not_requeued() -> None:
    queue = ReviewQueue(cards=[graduated(1)])

    queue.complete(1, Grade.AGAIN)

    assert len(queue.cards) == 1
    assert queue.is_finished() is True


def test_new_card_failure_is_not_requeued() -> None:
    queue = ReviewQueue(cards=[new(1)])

    queue.complete(1, Grade.AGAIN)

    assert len(queue.cards) == 1


def test_retry_comes_last_not_next() -> None:
    """A retry must not jump ahead of cards the learner has not seen."""
    queue = ReviewQueue(cards=[learning(1), learning(2)])
    queue.complete(1, Grade.AGAIN)

    assert [c.card_id for c in queue.remaining()] == [2]


def test_second_failure_exhausts_the_retry() -> None:
    queue = ReviewQueue(cards=[learning(1)])
    queue.complete(1, Grade.AGAIN)  # retry queued
    queue.complete(1, Grade.AGAIN)  # retry used up

    assert len(queue.cards) == 2
    assert queue.is_finished() is True


def test_a_success_on_retry_consumes_the_card() -> None:
    queue = ReviewQueue(cards=[learning(1)])
    queue.complete(1, Grade.AGAIN)

    queue.complete(1, Grade.GOOD)

    assert queue.is_finished() is True
    assert len(queue.cards) == 2


def test_completing_an_unknown_card_is_ignored() -> None:
    queue = ReviewQueue(cards=[learning(1)])

    assert queue.complete(999, Grade.GOOD) is None
    assert len(queue.cards) == 1


def test_graded_card_is_no_longer_remaining() -> None:
    queue = ReviewQueue(cards=[learning(1), learning(2)])

    queue.complete(1, Grade.GOOD)

    assert [c.card_id for c in queue.remaining()] == [2]
