"""Building a review queue.

Pure functions over plain dataclasses. The SQL to find *candidate* cards lives
in the service layer; deciding what order they go in, and whether a failed card
gets another look, happens here where it is easy to test.
"""

from dataclasses import dataclass, field

from app.services.srs.types import Grade, Phase

# A brand-new card gets at most this many attempts inside one session. Two is
# deliberate: enough to catch a genuine miss, not enough for recall to feel
# easy. Repeating further would inflate the learner's own estimate of what they
# know and push the interval out on evidence that will not hold tomorrow.
MAX_ATTEMPTS_PER_SESSION = 2


@dataclass(frozen=True, slots=True)
class QueueCard:
    """One card the learner will be shown, with its scheduling context."""

    card_id: int
    #: True when this card has never been studied by this learner.
    is_new: bool = False
    #: Phase from the learner's last review, or None for a new card.
    phase: Phase | None = None
    #: How many times it has already come up in this session.
    attempts: int = 0

    @property
    def may_retry(self) -> bool:
        """Whether a failure here earns another look in this session.

        Deliberately excludes RELEARNING. A card the learner had graduated and
        then blanked usually means the interval was too aggressive, not that
        they need to cram it again thirty seconds later. Letting them retry
        would convert a genuine difficulty signal into a lucky second look.

        New cards also do not retry: there is no earlier grade to override, so
        a second attempt tells us nothing about scheduling.
        """
        if self.is_new or self.phase is Phase.RELEARNING:
            return False
        return self.attempts < MAX_ATTEMPTS_PER_SESSION


@dataclass(slots=True)
class ReviewQueue:
    """The ordered set of cards for one session."""

    cards: list[QueueCard] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.cards)

    def remaining(self) -> list[QueueCard]:
        """Cards still to show, in order."""
        return [c for c in self.cards if c.attempts == 0]

    def complete(self, card_id: int, grade: Grade) -> QueueCard | None:
        """Record a grade and, if the card may retry, re-queue it at the end.

        Re-queueing appends rather than inserting, so retries are seen only
        after every fresh card has had a turn. One impossible card then cannot
        crowd out the rest of the session.
        """
        for index, card in enumerate(self.cards):
            if card.card_id != card_id:
                continue

            updated = QueueCard(
                card_id=card.card_id,
                is_new=card.is_new,
                phase=_phase_after(grade, card),
                attempts=card.attempts + 1,
            )
            self.cards[index] = updated

            if updated.may_retry:
                self.cards.append(
                    QueueCard(
                        card_id=card.card_id,
                        is_new=False,
                        phase=updated.phase,
                        attempts=updated.attempts,
                    )
                )
            return updated

        return None

    def is_finished(self) -> bool:
        return not self.remaining()


def _phase_after(grade: Grade, card: QueueCard) -> Phase:
    """Best guess at the phase the scheduler will land in.

    The service layer gets the authoritative value back from the scheduler and
    stores it; this is only used to decide retry eligibility immediately.
    """
    if card.is_new:
        # Either way a never-studied card is still in its learning phase.
        return Phase.LEARNING
    if grade is Grade.AGAIN:
        return Phase.RELEARNING if card.phase is Phase.REVIEW else Phase.LEARNING
    return Phase.LEARNING if card.phase is Phase.LEARNING else Phase.REVIEW
