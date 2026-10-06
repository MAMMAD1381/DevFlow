"""The due-card query, against a real database.

This is where the "lazy CardState" promise is either true or false: if the
NOT EXISTS is wrong, enrolling in a course shows every card at once.

Cutoff semantics, because the arithmetic is easy to get backwards:

    new_cutoff = now - delay_days
    eligible   = enrollment.created_at <= new_cutoff

So a card is eligible once `delay_days` have passed since enrolling. To
suppress the new-card branch entirely, pass a cutoff earlier than the
enrollment time.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.learning import get_due_cards
from app.models.course import Card, Course, Lesson
from app.models.enrollment import Enrollment
from app.models.srs import CardState
from app.models.user import User

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)

_course_seq = 0


async def _course_with_cards(db: AsyncSession, *, count: int) -> Course:
    """Create a course with ``count`` cards in one lesson.

    The slug must be unique per call -- several tests ask for the same count.
    """
    global _course_seq
    _course_seq += 1

    course = Course(slug=f"c{_course_seq}", title="Course", level="A1")
    db.add(course)
    await db.flush()

    lesson = Lesson(course_id=course.id, title="Lesson 1", position=1)
    db.add(lesson)
    await db.flush()

    for index in range(count):
        db.add(
            Card(
                lesson_id=lesson.id,
                prompt=f"card {index}",
                answer=f"answer {index}",
                position=index,
            )
        )
    await db.flush()
    return course


async def _enroll(
    db: AsyncSession,
    *,
    user: User,
    course: Course,
    enrolled_at: datetime,
    delay_days: int = 1,
) -> Enrollment:
    """Enroll with an explicit start time.

    ``Enrollment.created_at`` defaults to the real wall clock, but these tests
    assert against a fixed NOW, so the fixture controls the clock.
    """
    enrollment = Enrollment(
        user_id=user.id,
        course_id=course.id,
        new_card_delay_days=delay_days,
        created_at=enrolled_at,
    )
    db.add(enrollment)
    await db.commit()
    return enrollment


async def _cards_of(db: AsyncSession, course: Course) -> list[Card]:
    lesson_ids = (
        (await db.execute(select(Lesson.id).where(Lesson.course_id == course.id)))
        .scalars()
        .all()
    )
    return (
        (await db.execute(select(Card).where(Card.lesson_id.in_(lesson_ids))))
        .scalars()
        .all()
    )


@pytest.mark.integration
async def test_enrolling_shows_no_cards_before_the_delay(
    db_session: AsyncSession,
    user: User,
) -> None:
    """The whole point of lazy creation: day one is not the whole course."""
    course = await _course_with_cards(db_session, count=50)
    await _enroll(db_session, user=user, course=course, enrolled_at=NOW, delay_days=1)

    # Enrolled now, one-day delay: nothing is eligible yet.
    due = await get_due_cards(
        db_session,
        user_id=user.id,
        course_id=course.id,
        now=NOW,
        new_cutoff=NOW - timedelta(days=1),
        new_card_limit=20,
    )

    assert due == []


@pytest.mark.integration
async def test_cards_become_available_after_the_delay(
    db_session: AsyncSession,
    user: User,
) -> None:
    course = await _course_with_cards(db_session, count=50)
    await _enroll(
        db_session,
        user=user,
        course=course,
        enrolled_at=NOW - timedelta(days=2),
        delay_days=1,
    )

    due = await get_due_cards(
        db_session,
        user_id=user.id,
        course_id=course.id,
        now=NOW,
        new_cutoff=NOW - timedelta(days=1),
        new_card_limit=20,
    )

    assert len(due) == 20


@pytest.mark.integration
async def test_new_card_limit_caps_the_queue(
    db_session: AsyncSession,
    user: User,
) -> None:
    course = await _course_with_cards(db_session, count=50)
    await _enroll(db_session, user=user, course=course, enrolled_at=NOW, delay_days=0)

    due = await get_due_cards(
        db_session,
        user_id=user.id,
        course_id=course.id,
        now=NOW,
        new_cutoff=NOW,
        new_card_limit=7,
    )

    assert len(due) == 7


@pytest.mark.integration
async def test_graduated_card_is_due_when_its_interval_has_elapsed(
    db_session: AsyncSession,
    user: User,
) -> None:
    course = await _course_with_cards(db_session, count=10)
    await _enroll(db_session, user=user, course=course, enrolled_at=NOW, delay_days=1)

    cards = await _cards_of(db_session, course)
    target = cards[0]
    db_session.add(
        CardState(
            user_id=user.id,
            card_id=target.id,
            interval_days=6.0,
            ease_factor=2.5,
            repetitions=2,
            lapses=0,
            phase="review",
            due_at=NOW - timedelta(days=1),
        )
    )
    await db_session.commit()

    # Cutoff predates enrolment, so the new-card branch contributes nothing
    # and this result can only have come from the graded branch.
    due = await get_due_cards(
        db_session,
        user_id=user.id,
        course_id=course.id,
        now=NOW,
        new_cutoff=NOW - timedelta(days=30),
        new_card_limit=20,
    )

    assert [card.id for card in due] == [target.id]


@pytest.mark.integration
async def test_card_is_not_due_before_its_interval_elapses(
    db_session: AsyncSession,
    user: User,
) -> None:
    course = await _course_with_cards(db_session, count=10)
    await _enroll(db_session, user=user, course=course, enrolled_at=NOW, delay_days=1)

    cards = await _cards_of(db_session, course)
    db_session.add(
        CardState(
            user_id=user.id,
            card_id=cards[0].id,
            interval_days=6.0,
            ease_factor=2.5,
            repetitions=2,
            lapses=0,
            phase="review",
            due_at=NOW + timedelta(days=4),
        )
    )
    await db_session.commit()

    due = await get_due_cards(
        db_session,
        user_id=user.id,
        course_id=course.id,
        now=NOW,
        new_cutoff=NOW - timedelta(days=30),
        new_card_limit=20,
    )

    assert due == []


@pytest.mark.integration
async def test_a_card_with_state_is_never_also_served_as_new(
    db_session: AsyncSession,
    user: User,
) -> None:
    """The duplicate bug: one card served twice because it matched both
    branches of the query in the same session."""
    course = await _course_with_cards(db_session, count=5)
    await _enroll(db_session, user=user, course=course, enrolled_at=NOW, delay_days=0)

    cards = await _cards_of(db_session, course)
    db_session.add(
        CardState(
            user_id=user.id,
            card_id=cards[0].id,
            interval_days=1.0,
            ease_factor=2.5,
            repetitions=1,
            lapses=0,
            phase="learning",
            due_at=NOW - timedelta(minutes=5),
        )
    )
    await db_session.commit()

    due = await get_due_cards(
        db_session,
        user_id=user.id,
        course_id=course.id,
        now=NOW,
        new_cutoff=NOW,
        new_card_limit=20,
    )

    ids = [card.id for card in due]
    assert len(ids) == len(set(ids)), "a card appeared twice in one session"
    assert ids[0] == cards[0].id, "graded cards are shown before new ones"
    assert len(ids) == 5


@pytest.mark.integration
async def test_cards_from_other_courses_are_excluded(
    db_session: AsyncSession,
    user: User,
) -> None:
    mine = await _course_with_cards(db_session, count=3)
    other = await _course_with_cards(db_session, count=3)
    await _enroll(db_session, user=user, course=mine, enrolled_at=NOW, delay_days=0)
    await _enroll(db_session, user=user, course=other, enrolled_at=NOW, delay_days=0)

    due = await get_due_cards(
        db_session,
        user_id=user.id,
        course_id=mine.id,
        now=NOW,
        new_cutoff=NOW,
        new_card_limit=20,
    )

    mine_ids = {card.id for card in await _cards_of(db_session, mine)}
    assert {card.id for card in due} == mine_ids
    assert len(due) == 3
