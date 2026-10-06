"""Data access for enrollment, scheduling state, and due-card lookup.

The two branches of :func:`get_due_cards` are the whole trick of lazy
``CardState`` creation:

* a card *with* a state row is due when ``due_at <= now``
* a card *without* one is due when the enrollment's new-card delay has elapsed

Neither branch can express the other. The NOT EXISTS is what makes enrolment
100 cards, not 500.
"""

from datetime import datetime

from sqlalchemy import and_, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.course import Card, Lesson
from app.models.enrollment import Enrollment
from app.models.srs import CardState


async def get_enrollment(
    db: AsyncSession,
    *,
    user_id: int,
    course_id: int,
) -> Enrollment | None:
    result = await db.execute(
        select(Enrollment).where(
            Enrollment.user_id == user_id,
            Enrollment.course_id == course_id,
            Enrollment.is_active.is_(True),
        )
    )
    return result.scalar_one_or_none()


async def get_card_states(
    db: AsyncSession,
    *,
    user_id: int,
    card_ids: list[int],
) -> dict[int, CardState]:
    """State for the given cards, keyed by card id.

    Cards the learner has never met are simply absent from the mapping --
    that absence *is* the "new" signal, rather than a row with a null value.
    """
    if not card_ids:
        return {}

    result = await db.execute(
        select(CardState).where(
            CardState.user_id == user_id,
            CardState.card_id.in_(card_ids),
        )
    )
    return {state.card_id: state for state in result.scalars().all()}


async def get_due_cards(
    db: AsyncSession,
    *,
    user_id: int,
    course_id: int,
    now: datetime,
    new_cutoff: datetime,
    new_card_limit: int,
) -> list[Card]:
    """Cards due for this learner in this course, graded before new.

    Args:
        new_cutoff: when a never-seen card becomes eligible. Computed from the
            enrollment's ``new_card_delay_days`` so day one is a ramp rather
            than the whole course at once.
        new_card_limit: cap on unseen cards in one session, so a queue built
            the moment a course opens stays a reasonable length.
    """
    graded = (
        select(Card)
        .join(CardState, CardState.card_id == Card.id)
        .join(Lesson, Lesson.id == Card.lesson_id)
        .where(
            CardState.user_id == user_id,
            CardState.due_at <= now,
            Card.is_active.is_(True),
            Lesson.course_id == course_id,
        )
        .order_by(CardState.due_at)
    )

    unseen = (
        select(Card)
        .join(Lesson, Lesson.id == Card.lesson_id)
        .where(Lesson.course_id == course_id, Card.is_active.is_(True))
        .where(
            ~exists().where(
                and_(
                    CardState.user_id == user_id,
                    CardState.card_id == Card.id,
                )
            )
        )
        # The delay lives on the enrollment, so only cards whose course is
        # enrolled and past the delay are eligible.
        .join(Enrollment, Enrollment.course_id == Lesson.course_id)
        .where(
            Enrollment.user_id == user_id,
            Enrollment.is_active.is_(True),
            Enrollment.created_at <= new_cutoff,
        )
        .order_by(Card.position)
        .limit(new_card_limit)
    )

    graded_cards = list((await db.execute(graded)).scalars().all())
    seen_ids = {card.id for card in graded_cards}

    new_cards = [
        card
        for card in (await db.execute(unseen)).scalars().all()
        if card.id not in seen_ids
    ]

    # Graded cards first: a memory that is decaying outranks a card that has
    # not been introduced yet.
    return graded_cards + new_cards
