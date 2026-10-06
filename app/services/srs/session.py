"""Rebuilding a session's queue from the snapshot and the answer log.

No mutable queue is stored. The two pieces already persisted are enough:

    owed[card]    = 1 (if card is in the snapshot) + count(retry_owed events)
    answered[card] = number of events recorded for that card

    pending = owed - answered

Which look remains is decided by whether the card has been answered at all.
The planned look is consumed by the *first* answer; anything left over after
that is a retry. So:

    pending_planned  = 1 if answered == 0 else 0
    pending_retries  = pending - pending_planned

That single rule is what makes a session resumable after a process restart.
"""

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RecordedAnswer:
    """The parts of a review event that queue reconstruction needs."""

    card_id: int
    retry_owed: bool


def owed_counts(snapshot: list[int], answers: list[RecordedAnswer]) -> Counter[int]:
    """How many times each card must be shown in total.

    Includes both the planned look and every look a retry granted.
    """
    owed: Counter[int] = Counter(snapshot)

    for answer in answers:
        if answer.retry_owed:
            owed[answer.card_id] += 1

    return owed


def answered_counts(answers: list[RecordedAnswer]) -> Counter[int]:
    """How many times each card has actually been answered."""
    return Counter(a.card_id for a in answers)


def _split_pending(
    snapshot: list[int],
    answers: list[RecordedAnswer],
) -> tuple[set[int], Counter[int]]:
    """Separate cards whose planned look remains from those with a retry left."""
    owed = owed_counts(snapshot, answers)
    answered = answered_counts(answers)

    pending_planned: set[int] = set()
    pending_retries: Counter[int] = Counter()

    for card_id in owed:
        remaining = owed[card_id] - answered[card_id]
        if remaining <= 0:
            continue
        if answered[card_id] == 0:
            pending_planned.add(card_id)
            pending_retries[card_id] = remaining - 1
        else:
            pending_retries[card_id] = remaining

    return pending_planned, pending_retries


def remaining_queue(
    snapshot: list[int],
    answers: list[RecordedAnswer],
) -> list[int]:
    """Card ids still to show, in the order they should appear.

    Cards from the plan come first in their planned order, then retries in the
    order they were granted. A card the learner blanked on is therefore seen
    again only after everything they have not yet attempted, so one impossible
    card cannot push the rest of the session behind it.
    """
    pending_planned, pending_retries = _split_pending(snapshot, answers)

    queue = [card_id for card_id in snapshot if card_id in pending_planned]

    # Grant each retry in turn, stopping once that card has no retries left.
    for answer in answers:
        if not answer.retry_owed:
            continue
        if pending_retries[answer.card_id] > 0:
            queue.append(answer.card_id)
            pending_retries[answer.card_id] -= 1

    return queue


def is_session_complete(snapshot: list[int], answers: list[RecordedAnswer]) -> bool:
    """True when no card owes another look."""
    owed = owed_counts(snapshot, answers)
    answered = answered_counts(answers)
    return all(answered[card_id] >= count for card_id, count in owed.items())
