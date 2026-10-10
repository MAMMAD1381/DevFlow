"""Building a review queue.

Pure functions over plain dataclasses. The SQL to find *candidate* cards lives
in the service layer; deciding what order they go in, and whether a failed card
gets another look, happens here where it is easy to test.
"""

from dataclasses import dataclass, field

from app.services.srs.types import Grade, Phase

# A card gets at most this many attempts inside one session. Two is deliberate:
# enough to catch a genuine miss, not enough for recall to feel easy. Repeating
# further would inflate the learner's own estimate of what they know and push
# the interval out on evidence that will not hold tomorrow.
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


def grants_retry(
    *,
    is_new: bool,
    phase: Phase | None,
    attempts: int,
    grade: Grade,
) -> bool:
    """Whether this answer leaves the card owed one more look this session.

    Args:
        is_new: whether the card had never been studied before this answer.
        phase: the phase the card was in *when it was shown*, not the one the
            scheduler moves it to. Deliberately so: a learner who blanks on a
            graduated card has an interval problem to fix tomorrow, not a card
            to cram again thirty seconds later, so REVIEW and RELEARNING alike
            are ineligible. The same argument rules out new cards -- there is
            no earlier grade to override, so a second attempt tells us nothing.
        attempts: how many times the card has now been shown in this session,
            counting the answer being graded.
        grade: the answer just given.

    Only AGAIN earns a retry. Re-showing a card the learner answered correctly
    would spend the session's scarcest resource -- their attention -- on a
    recall that already succeeded.
    """
    if grade is not Grade.AGAIN:
        return False
    if is_new or phase is not Phase.LEARNING:
        return False
    return attempts < MAX_ATTEMPTS_PER_SESSION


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
        """Record a grade and, if it earned one, re-queue the card at the end.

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

            # Eligibility reads the card as the learner saw it: the phase when
            # it was shown decides whether a failure here deserves another look.
            if grants_retry(
                is_new=card.is_new,
                phase=card.phase,
                attempts=updated.attempts,
                grade=grade,
            ):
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
    stores it; here it records what phase this card will be *shown* with if it
    comes back as a retry, which is what the next retry decision then reads.
    """
    if card.is_new:
        # Either way a never-studied card is still in its learning phase.
        return Phase.LEARNING
    if grade is Grade.AGAIN:
        return Phase.RELEARNING if card.phase is Phase.REVIEW else Phase.LEARNING
    return Phase.LEARNING if card.phase is Phase.LEARNING else Phase.REVIEW
