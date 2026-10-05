"""Specification for the review queue and retry policy.

The policy under test: a card earns at most one extra look per session, and
only when it is in the learning phase. New cards never retry. Cards that had
graduated and then failed never retry.
"""

from app.services.srs.queue import MAX_ATTEMPTS_PER_SESSION, QueueCard, ReviewQueue
from app.services.srs.types import Grade, Phase


def learning(card_id: int = 1) -> QueueCard:
    return QueueCard(card_id=card_id, phase=Phase.LEARNING)


def graduated(card_id: int = 1) -> QueueCard:
    return QueueCard(card_id=card_id, phase=Phase.REVIEW)


def new(card_id: int = 1) -> QueueCard:
    return QueueCard(card_id=card_id, is_new=True)


# --- building ------------------------------------------------------------


def test_empty_queue_is_finished() -> None:
    assert ReviewQueue().is_finished() is True


def test_cards_are_shown_in_order() -> None:
    queue = ReviewQueue(cards=[learning(1), learning(2), learning(3)])

    assert [c.card_id for c in queue.remaining()] == [1, 2, 3]


def test_length_counts_the_whole_queue() -> None:
    assert len(ReviewQueue(cards=[learning(1), learning(2)])) == 2


# --- retry eligibility ---------------------------------------------------


def test_learning_card_may_retry() -> None:
    assert learning().may_retry is True


def test_relearning_card_may_not_retry() -> None:
    assert QueueCard(card_id=1, phase=Phase.RELEARNING).may_retry is False


def test_new_card_may_not_retry() -> None:
    """There is no earlier grade to override for a card never studied."""
    assert new().may_retry is False


def test_card_at_the_attempt_cap_may_not_retry() -> None:
    spent = QueueCard(
        card_id=1,
        phase=Phase.LEARNING,
        attempts=MAX_ATTEMPTS_PER_SESSION,
    )

    assert spent.may_retry is False


# --- completing a card ---------------------------------------------------


def test_success_consumes_its_turn() -> None:
    queue = ReviewQueue(cards=[learning(1)])

    queue.complete(1, Grade.GOOD)

    assert queue.remaining() == []
    assert queue.is_finished() is True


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
