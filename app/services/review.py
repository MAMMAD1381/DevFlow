"""Review sessions: opening one, and recording an answer in one.

Two invariants make the loop restartable, and both hold in this module:

* ``Review.queue_snapshot`` is written once, when the session opens, and never
  touched again. It is the plan.
* ``ReviewEvent`` is append-only. It is what actually happened.

The queue at any moment is therefore *derived* -- ``remaining_queue`` over the
plan plus the log -- rather than stored. Nothing mutates a queue in place, so a
process restarting mid-session resumes on exactly the cards the learner had
left, and a grade cannot commit a scheduling change without the event that
explains it.

Every public function owns its transaction boundary; routes never commit.
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import learning as learning_crud
from app.exceptions.base import ConflictError, NotFoundError
from app.models.course import Card
from app.models.review import Review, ReviewEvent
from app.models.srs import CardState
from app.models.user import utc_now
from app.schemas.review import (
    AnswerSubmit,
    CardPrompt,
    GradedCard,
    GradeResponse,
    ReviewSessionResponse,
    ReviewStatusResponse,
)
from app.services.srs.queue import grants_retry
from app.services.srs.scheduler import Scheduler
from app.services.srs.session import RecordedAnswer, remaining_queue
from app.services.srs.sm2 import Sm2Scheduler
from app.services.srs.types import Phase, SrsState

# Cap on never-seen cards introduced in one session, so a queue built the
# moment a course opens stays a reasonable length rather than the whole course.
NEW_CARD_LIMIT = 20

# Behind the Scheduler protocol, so swapping in FSRS touches only this line.
_scheduler: Scheduler = Sm2Scheduler()


async def start_review(
    db: AsyncSession,
    *,
    user_id: int,
    course_id: int,
) -> ReviewSessionResponse:
    """Open a session over whatever is due, and hand back the first card.

    A session is only created when there is something to review: an empty
    ``Review`` row would be a session that never happened, and the history
    table is the wrong place to record those.

    Raises:
        NotFoundError: this user has no active enrollment in this course.
            Answered 404 rather than 403 so an unenrolled learner learns
            nothing about which courses exist.
    """
    enrollment = await learning_crud.get_enrollment(
        db, user_id=user_id, course_id=course_id
    )
    if enrollment is None:
        raise NotFoundError("You are not enrolled in this course.")

    now = utc_now()
    # Eligibility is "the delay has elapsed since enrolling", which rearranged
    # is `enrollment.created_at <= now - delay_days`.
    cards = await learning_crud.get_due_cards(
        db,
        user_id=user_id,
        course_id=course_id,
        now=now,
        new_cutoff=now - timedelta(days=enrollment.new_card_delay_days),
        new_card_limit=NEW_CARD_LIMIT,
    )

    if not cards:
        return ReviewSessionResponse(
            review_id=None,
            course_id=course_id,
            card=None,
            remaining=0,
            complete=True,
            detail="No cards are due right now.",
        )

    review = Review(
        user_id=user_id,
        mode="review",
        queue_snapshot=[card.id for card in cards],
    )
    db.add(review)
    # Flush to allocate the id, then commit only once the session row and its
    # first prompt are both known good -- one transaction or neither.
    await db.flush()

    prompt = await _card_prompt(db, user_id=user_id, card=cards[0], answers=[])
    response = ReviewSessionResponse(
        review_id=review.id,
        course_id=course_id,
        card=prompt,
        remaining=len(cards),
        complete=False,
    )
    await db.commit()
    return response


async def submit_answer(
    db: AsyncSession,
    *,
    user_id: int,
    review_id: int,
    payload: AnswerSubmit,
) -> GradeResponse:
    """Record one grade and return the next card, atomically.

    The scheduling state, the event log, and the session's progress move
    together: either the answer is fully recorded and the learner sees what
    comes next, or nothing happened at all.

    Raises:
        NotFoundError: no such session for this user, or its card is gone.
        ConflictError: the session is over, or this is not the card it is
            currently showing -- an out-of-order submission would otherwise
            corrupt the derived queue.
    """
    review = await _owned_review(db, user_id=user_id, review_id=review_id)

    if review.completed_at is not None:
        raise ConflictError("This review session is already complete.")

    answers = _answers_of(review)
    queue = remaining_queue(review.queue_snapshot, answers)
    if not queue or queue[0] != payload.card_id:
        raise ConflictError(
            f"Card {payload.card_id} is not the next card in this session."
        )

    card = await db.get(Card, payload.card_id)
    if card is None:
        raise NotFoundError("That card is no longer available.")

    now = utc_now()
    states = await learning_crud.get_card_states(
        db, user_id=user_id, card_ids=[card.id]
    )
    state = states.get(card.id)

    before = _to_srs_state(state)
    after = _scheduler.schedule(before, payload.grade, now)
    attempts = sum(1 for answer in answers if answer.card_id == card.id) + 1
    retry = grants_retry(
        is_new=state is None,
        # The phase as shown, not the one the scheduler just produced: that is
        # the phase the learner was actually looking at.
        phase=Phase(state.phase) if state is not None else None,
        attempts=attempts,
        grade=payload.grade,
    )

    _write_state(db, state, user_id=user_id, card_id=card.id, updated=after, now=now)
    db.add(
        ReviewEvent(
            review_id=review.id,
            user_id=user_id,
            card_id=card.id,
            grade=payload.grade.value,
            is_correct=payload.grade.is_success,
            interval_before_days=before.interval_days,
            interval_after_days=after.interval_days,
            ease_before=before.ease_factor,
            ease_after=after.ease_factor,
            latency_ms=payload.latency_ms,
            retry_owed=retry,
            payload={"attempt": attempts, "phase_before": before.phase.value},
            occurred_at=now,
        )
    )

    review.cards_reviewed += 1
    answers_after = [*answers, RecordedAnswer(card_id=card.id, retry_owed=retry)]
    queue_after = remaining_queue(review.queue_snapshot, answers_after)
    if not queue_after:
        review.completed_at = now

    # Flush inside the transaction so the next prompt reads the state this very
    # grade wrote -- which matters when a retry puts the same card back on top.
    await db.flush()

    next_card = await db.get(Card, queue_after[0]) if queue_after else None
    next_prompt = None
    if next_card is not None:
        next_prompt = await _card_prompt(
            db, user_id=user_id, card=next_card, answers=answers_after
        )

    response = GradeResponse(
        review_id=review.id,
        graded=GradedCard(
            card_id=card.id,
            grade=payload.grade,
            is_correct=payload.grade.is_success,
            answer=card.answer,
            interval_days=after.interval_days,
            due_at=after.due_at,
            phase=after.phase.value,
            retry_owed=retry,
        ),
        card=next_prompt,
        remaining=len(queue_after),
        complete=not queue_after,
        cards_reviewed=review.cards_reviewed,
    )
    await db.commit()
    return response


async def get_review_status(
    db: AsyncSession,
    *,
    user_id: int,
    review_id: int,
) -> ReviewStatusResponse:
    """Return where a session stands, so a client can resume after a reload.

    The read side of the same reconstruction :func:`submit_answer` performs: the
    next card is *derived* from the plan plus the append-only log, never stored.
    A client holding nothing but the id lands on exactly the card the learner
    had left -- retries owed included -- because there is no in-memory queue to
    lose. This function only reads; it never commits.

    Raises:
        NotFoundError: no such session for this user.
    """
    review = await _owned_review(db, user_id=user_id, review_id=review_id)

    answers = _answers_of(review)
    queue = remaining_queue(review.queue_snapshot, answers)

    next_prompt: CardPrompt | None = None
    if queue:
        next_card = await db.get(Card, queue[0])
        if next_card is not None:
            next_prompt = await _card_prompt(
                db, user_id=user_id, card=next_card, answers=answers
            )

    return ReviewStatusResponse(
        review_id=review.id,
        mode=review.mode,
        started_at=review.started_at,
        completed_at=review.completed_at,
        card=next_prompt,
        remaining=len(queue),
        complete=not queue,
        cards_reviewed=review.cards_reviewed,
    )


async def _owned_review(db: AsyncSession, *, user_id: int, review_id: int) -> Review:
    """Load a session only if it belongs to this learner.

    Someone else's session is reported as missing rather than forbidden: 404
    keeps the id space private and costs the same single query either way.
    """
    result = await db.execute(
        select(Review).where(Review.id == review_id, Review.user_id == user_id)
    )
    review = result.scalar_one_or_none()
    if review is None:
        raise NotFoundError("Review session not found.")
    return review


async def _card_prompt(
    db: AsyncSession,
    *,
    user_id: int,
    card: Card,
    answers: list[RecordedAnswer],
) -> CardPrompt:
    """Load this card's text and personal context, on demand.

    Called one card at a time rather than for the whole queue: the plan is a
    list of ids, so a session never holds every prompt in memory at once.
    """
    states = await learning_crud.get_card_states(
        db, user_id=user_id, card_ids=[card.id]
    )
    state = states.get(card.id)

    return CardPrompt(
        card_id=card.id,
        lesson_id=card.lesson_id,
        card_type=card.card_type,
        prompt=card.prompt,
        payload=card.payload,
        attempt=sum(1 for answer in answers if answer.card_id == card.id) + 1,
        is_new=state is None,
        phase=state.phase if state is not None else None,
    )


def _answers_of(review: Review) -> list[RecordedAnswer]:
    """The event log reduced to what queue reconstruction cares about."""
    return [
        RecordedAnswer(card_id=event.card_id, retry_owed=event.retry_owed)
        for event in review.events
    ]


def _to_srs_state(state: CardState | None) -> SrsState:
    """The scheduler's view of a card, or the fresh-card default.

    The absence of a row *is* the "new" signal, so a never-seen card starts
    from the dataclass defaults rather than from a placeholder row.
    """
    if state is None:
        return SrsState()
    return SrsState(
        interval_days=state.interval_days,
        ease_factor=state.ease_factor,
        repetitions=state.repetitions,
        lapses=state.lapses,
        phase=Phase(state.phase),
        due_at=state.due_at,
        last_reviewed_at=state.last_reviewed_at,
        is_leech=state.is_leech,
    )


def _write_state(
    db: AsyncSession,
    state: CardState | None,
    *,
    user_id: int,
    card_id: int,
    updated: SrsState,
    now: datetime,
) -> None:
    """Persist the scheduler's output, creating the row on first touch.

    Lazy creation is the point: a row exists only once the learner has actually
    studied the card, which is what keeps enrolling in a 500-card course a
    100-card ramp rather than 500 cards due at once.
    """
    if state is None:
        state = CardState(user_id=user_id, card_id=card_id, created_at=now)
        db.add(state)

    state.interval_days = updated.interval_days
    state.ease_factor = updated.ease_factor
    state.repetitions = updated.repetitions
    state.lapses = updated.lapses
    state.phase = updated.phase.value
    # SM-2 always returns a due date; the column is non-nullable.
    state.due_at = updated.due_at if updated.due_at is not None else now
    state.last_reviewed_at = updated.last_reviewed_at
    state.is_leech = updated.is_leech
