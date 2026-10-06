"""Specification for rebuilding a session queue from the snapshot and log.

These tests double as the restart story: whatever sequence of answers led to
this state, the derived queue must be the same one the learner was seeing.
"""

from app.services.srs.session import (
    RecordedAnswer,
    is_session_complete,
    owed_counts,
    remaining_queue,
)

SNAPSHOT = [10, 20, 30]


def answer(card_id: int, *, retry: bool = False) -> RecordedAnswer:
    return RecordedAnswer(card_id=card_id, retry_owed=retry)


# --- owed counts ---------------------------------------------------------


def test_untouched_plan_owes_every_card() -> None:
    assert owed_counts(SNAPSHOT, []) == {10: 1, 20: 1, 30: 1}


def test_plain_answer_consumes_the_planned_look() -> None:
    owed = owed_counts(SNAPSHOT, [answer(10)])

    assert owed[10] == 1  # still counted, but now answered
    assert remaining_queue(SNAPSHOT, [answer(10)]) == [20, 30]


def test_retry_adds_one_more_expected_look() -> None:
    answers = [answer(10, retry=True)]

    assert owed_counts(SNAPSHOT, answers)[10] == 2


# --- remaining queue -----------------------------------------------------


def test_fresh_session_shows_the_plan_in_order() -> None:
    assert remaining_queue(SNAPSHOT, []) == [10, 20, 30]


def test_answers_drop_cards_from_the_front() -> None:
    answers = [answer(10), answer(20)]

    assert remaining_queue(SNAPSHOT, answers) == [30]


def test_retry_comes_after_everything_unseen() -> None:
    answers = [answer(10, retry=True)]

    assert remaining_queue(SNAPSHOT, answers) == [20, 30, 10]


def test_retry_is_owed_until_it_is_answered() -> None:
    answers = [answer(10, retry=True), answer(20), answer(30)]

    assert remaining_queue(SNAPSHOT, answers) == [10]


def test_completing_the_retry_finishes_the_session() -> None:
    answers = [
        answer(10, retry=True),
        answer(20),
        answer(30),
        answer(10),
    ]

    assert remaining_queue(SNAPSHOT, answers) == []
    assert is_session_complete(SNAPSHOT, answers) is True


def test_no_retry_means_session_ends_sooner() -> None:
    answers = [answer(10), answer(20), answer(30)]

    assert remaining_queue(SNAPSHOT, answers) == []
    assert is_session_complete(SNAPSHOT, answers) is True


# --- completion ----------------------------------------------------------


def test_fresh_session_is_not_complete() -> None:
    assert is_session_complete(SNAPSHOT, []) is False


def test_session_with_retries_pending_is_not_complete() -> None:
    answers = [answer(10, retry=True), answer(20), answer(30)]

    assert is_session_complete(SNAPSHOT, answers) is False


def test_empty_plan_is_complete() -> None:
    assert is_session_complete([], []) is True


# --- retry ordering across several retries -------------------------------


def test_retries_keep_the_order_they_were_granted() -> None:
    answers = [
        answer(10, retry=True),
        answer(20, retry=True),
        answer(30),
    ]

    assert remaining_queue(SNAPSHOT, answers) == [10, 20]


def test_rebuilding_gives_the_same_queue_every_time() -> None:
    """This is the restart guarantee: reconstruction is deterministic."""
    answers = [answer(10, retry=True), answer(20)]

    first = remaining_queue(SNAPSHOT, answers)
    second = remaining_queue(SNAPSHOT, answers)

    assert first == second == [30, 10]
