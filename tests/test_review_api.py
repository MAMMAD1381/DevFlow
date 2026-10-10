"""The review loop, through the HTTP surface.

Covers the two calls a client actually makes -- open a session, grade the card
it shows -- and the guarantees underneath them: the answer stays hidden until
the grade, a grade commits as one transaction, and the plan written at open
time never changes even when a retry extends the session.
"""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.course import Card, Course, Lesson
from app.models.enrollment import Enrollment
from app.models.review import Review, ReviewEvent
from app.models.srs import CardState
from app.models.user import User

REVIEWS_URL = "/api/v1/reviews"
LOGIN_URL = "/api/v1/auth/login"
SIGNUP_URL = "/api/v1/auth/signup"

_course_seq = 0


async def _course(db: AsyncSession, *, cards: int) -> Course:
    """A course with ``cards`` prompts in a single lesson."""
    global _course_seq
    _course_seq += 1

    course = Course(slug=f"review{_course_seq}", title="Course", level="A1")
    db.add(course)
    await db.flush()

    lesson = Lesson(course_id=course.id, title="Lesson 1", position=1)
    db.add(lesson)
    await db.flush()

    for index in range(cards):
        db.add(
            Card(
                lesson_id=lesson.id,
                prompt=f"prompt {index}",
                answer=f"answer {index}",
                position=index,
            )
        )
    await db.commit()
    return course


async def _enroll(
    db: AsyncSession, *, user: User, course: Course, delay_days: int = 0
) -> Enrollment:
    enrollment = Enrollment(
        user_id=user.id,
        course_id=course.id,
        new_card_delay_days=delay_days,
    )
    db.add(enrollment)
    await db.commit()
    return enrollment


async def _study_card(db: AsyncSession, *, user: User, card_id: int) -> None:
    """Put a card into an already-studied state whose interval has elapsed."""
    db.add(
        CardState(
            user_id=user.id,
            card_id=card_id,
            interval_days=1.0,
            ease_factor=2.5,
            repetitions=1,
            lapses=0,
            phase="learning",
            due_at=datetime.now(UTC) - timedelta(minutes=5),
        )
    )
    await db.commit()


async def _card_ids(db: AsyncSession) -> list[int]:
    cards = (await db.execute(select(Card).order_by(Card.position))).scalars().all()
    return [card.id for card in cards]


async def _open(
    client: AsyncClient, headers: dict[str, str], course_id: int
) -> Response:
    return await client.post(
        REVIEWS_URL, json={"course_id": course_id}, headers=headers
    )


async def _grade(
    client: AsyncClient,
    headers: dict[str, str],
    review_id: int,
    *,
    card_id: int,
    grade: str,
) -> Response:
    return await client.post(
        f"{REVIEWS_URL}/{review_id}/cards",
        json={"card_id": card_id, "grade": grade},
        headers=headers,
    )


# --- opening a session ----------------------------------------------------


@pytest.mark.integration
async def test_open_returns_the_first_card_without_its_answer(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    course = await _course(db_session, cards=3)
    await _enroll(db_session, user=user, course=course)

    response = await _open(client, auth_headers, course.id)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["review_id"] > 0
    assert body["remaining"] == 3
    assert body["complete"] is False
    assert body["card"]["prompt"] == "prompt 0"
    assert body["card"]["attempt"] == 1
    assert body["card"]["is_new"] is True
    # The reveal is the whole point of the loop; it must not be here yet.
    assert "answer" not in body["card"]


@pytest.mark.integration
async def test_open_requires_a_token(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
) -> None:
    course = await _course(db_session, cards=1)
    await _enroll(db_session, user=user, course=course)

    response = await client.post(REVIEWS_URL, json={"course_id": course.id})

    assert response.status_code == 401


@pytest.mark.integration
async def test_open_without_enrollment_is_404(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    course = await _course(db_session, cards=1)

    response = await _open(client, auth_headers, course.id)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.integration
async def test_nothing_due_creates_no_session(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """Nothing due is a normal outcome, not a failure -- and not a row."""
    course = await _course(db_session, cards=5)
    await _enroll(db_session, user=user, course=course, delay_days=1)

    response = await _open(client, auth_headers, course.id)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["review_id"] is None
    assert body["card"] is None
    assert body["remaining"] == 0
    assert body["complete"] is True
    assert body["detail"]

    assert (await db_session.execute(select(Review))).scalars().all() == []


# --- grading --------------------------------------------------------------


@pytest.mark.integration
async def test_grading_returns_the_next_card_and_the_reveal(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    course = await _course(db_session, cards=3)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()
    first_id = opened["card"]["card_id"]

    response = await _grade(
        client,
        auth_headers,
        opened["review_id"],
        card_id=first_id,
        grade="good",
    )

    assert response.status_code == 200, response.text
    body = response.json()
    graded = body["graded"]
    assert graded["card_id"] == first_id
    assert graded["grade"] == "good"
    assert graded["is_correct"] is True
    assert graded["answer"] == "answer 0"
    assert graded["interval_days"] == 1.0
    assert graded["phase"] == "learning"
    assert graded["retry_owed"] is False
    assert graded["due_at"] is not None
    assert body["remaining"] == 2
    assert body["complete"] is False
    assert body["cards_reviewed"] == 1
    assert body["card"]["card_id"] != first_id


@pytest.mark.integration
async def test_grading_writes_state_event_and_progress_together(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """One answer means one commit: all three effects or none."""
    course = await _course(db_session, cards=3)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()
    review_id = opened["review_id"]
    first_id = opened["card"]["card_id"]

    response = await _grade(
        client, auth_headers, review_id, card_id=first_id, grade="good"
    )
    assert response.status_code == 200, response.text

    state = (
        (
            await db_session.execute(
                select(CardState).where(CardState.card_id == first_id)
            )
        )
        .scalars()
        .one()
    )
    assert state.repetitions == 1
    assert state.phase == "learning"
    assert state.due_at is not None
    assert state.due_at > datetime.now(UTC)

    events = (await db_session.execute(select(ReviewEvent))).scalars().all()
    assert len(events) == 1
    assert events[0].review_id == review_id
    assert events[0].grade == "good"
    assert events[0].retry_owed is False

    review = await db_session.get(Review, review_id)
    assert review is not None
    assert review.cards_reviewed == 1
    assert review.completed_at is None


@pytest.mark.integration
async def test_a_new_card_failure_ends_the_session(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """A never-studied card has no earlier grade to override, so no retry."""
    course = await _course(db_session, cards=1)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()

    response = await _grade(
        client,
        auth_headers,
        opened["review_id"],
        card_id=opened["card"]["card_id"],
        grade="again",
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["graded"]["is_correct"] is False
    assert body["graded"]["retry_owed"] is False
    assert body["complete"] is True
    assert body["remaining"] == 0
    assert body["card"] is None


@pytest.mark.integration
async def test_a_failed_learning_card_comes_back_before_the_session_ends(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """The retry policy, end to end: one extra look, then the cap bites."""
    course = await _course(db_session, cards=1)
    await _enroll(db_session, user=user, course=course)
    [card_id] = await _card_ids(db_session)
    await _study_card(db_session, user=user, card_id=card_id)
    opened = (await _open(client, auth_headers, course.id)).json()
    review_id = opened["review_id"]
    assert opened["card"]["is_new"] is False
    assert opened["card"]["phase"] == "learning"

    first = await _grade(
        client, auth_headers, review_id, card_id=card_id, grade="again"
    )

    assert first.status_code == 200, first.text
    body = first.json()
    assert body["graded"]["retry_owed"] is True
    assert body["complete"] is False
    assert body["remaining"] == 1
    assert body["card"]["card_id"] == card_id
    assert body["card"]["attempt"] == 2

    # The plan is the plan: the retry lives in the log, not in the snapshot.
    review = await db_session.get(Review, review_id)
    assert review is not None
    assert review.queue_snapshot == [card_id]

    second = await _grade(
        client, auth_headers, review_id, card_id=card_id, grade="again"
    )

    assert second.status_code == 200, second.text
    # Two attempts is the cap, however hard the card is.
    assert second.json()["graded"]["retry_owed"] is False
    assert second.json()["complete"] is True

    events = (await db_session.execute(select(ReviewEvent))).scalars().all()
    assert [event.retry_owed for event in events] == [True, False]


@pytest.mark.integration
async def test_grading_a_card_the_session_is_not_showing_is_409(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """Out of order means the derived queue would be wrong; nothing commits."""
    course = await _course(db_session, cards=3)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()
    second_id = (await _card_ids(db_session))[1]

    response = await _grade(
        client, auth_headers, opened["review_id"], card_id=second_id, grade="good"
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert (await db_session.execute(select(ReviewEvent))).scalars().all() == []


@pytest.mark.integration
async def test_a_completed_session_rejects_further_answers(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    course = await _course(db_session, cards=1)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()
    review_id = opened["review_id"]
    card_id = opened["card"]["card_id"]

    done = await _grade(client, auth_headers, review_id, card_id=card_id, grade="good")
    assert done.status_code == 200, done.text
    assert done.json()["complete"] is True

    again = await _grade(client, auth_headers, review_id, card_id=card_id, grade="good")

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "conflict"


@pytest.mark.integration
async def test_grading_another_users_session_is_404(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """Someone else's session is reported as missing, not as forbidden."""
    course = await _course(db_session, cards=2)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()

    await client.post(
        SIGNUP_URL,
        json={
            "username": "bob",
            "email": "bob@example.com",
            "password": "correct horse battery",
        },
    )
    login = await client.post(
        LOGIN_URL,
        json={"email": "bob@example.com", "password": "correct horse battery"},
    )
    assert login.status_code == 200, login.text
    bob = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = await _grade(
        client,
        bob,
        opened["review_id"],
        card_id=opened["card"]["card_id"],
        grade="good",
    )

    assert response.status_code == 404
    assert (await db_session.execute(select(ReviewEvent))).scalars().all() == []


@pytest.mark.integration
async def test_a_full_session_finishes_and_leaves_the_plan_untouched(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    course = await _course(db_session, cards=2)
    await _enroll(db_session, user=user, course=course)
    ids = await _card_ids(db_session)
    opened = (await _open(client, auth_headers, course.id)).json()
    review_id = opened["review_id"]

    for card_id in ids:
        graded = await _grade(
            client, auth_headers, review_id, card_id=card_id, grade="easy"
        )
        assert graded.status_code == 200, graded.text

    final = graded.json()
    assert final["complete"] is True
    assert final["remaining"] == 0
    assert final["card"] is None
    assert final["cards_reviewed"] == 2

    review = await db_session.get(Review, review_id)
    assert review is not None
    assert review.queue_snapshot == ids
    assert review.completed_at is not None
    assert review.cards_reviewed == 2

    events = (await db_session.execute(select(ReviewEvent))).scalars().all()
    assert len(events) == 2


# --- resuming a session ---------------------------------------------------


async def _status(
    client: AsyncClient, headers: dict[str, str], review_id: int
) -> Response:
    return await client.get(f"{REVIEWS_URL}/{review_id}", headers=headers)


@pytest.mark.integration
async def test_resume_lands_on_the_next_card_as_if_the_client_never_left(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """The restart guarantee, through HTTP: reload lands where you left off.

    Grade the first card, then resume with nothing but the id. The card handed
    back must be the same one the grade step pointed at -- reconstructed from the
    plan and the log, not remembered anywhere.
    """
    course = await _course(db_session, cards=3)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()
    review_id = opened["review_id"]
    first_id = opened["card"]["card_id"]

    graded = await _grade(
        client, auth_headers, review_id, card_id=first_id, grade="good"
    )
    assert graded.status_code == 200, graded.text
    next_after_grade = graded.json()["card"]["card_id"]

    resumed = await _status(client, auth_headers, review_id)

    assert resumed.status_code == 200, resumed.text
    body = resumed.json()
    assert body["review_id"] == review_id
    assert body["mode"] == "review"
    assert body["complete"] is False
    assert body["remaining"] == 2
    assert body["cards_reviewed"] == 1
    assert body["card"]["card_id"] == next_after_grade
    assert "answer" not in body["card"]


@pytest.mark.integration
async def test_resume_reconstructs_a_retry_owed_mid_session(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """A card owed one more look is still owed after a reload.

    The retry lives only in the event log, so a resume that cannot see the
    in-memory queue has to rebuild the debt from the log alone. This is the case
    a stored queue would get wrong.
    """
    course = await _course(db_session, cards=1)
    await _enroll(db_session, user=user, course=course)
    [card_id] = await _card_ids(db_session)
    await _study_card(db_session, user=user, card_id=card_id)
    opened = (await _open(client, auth_headers, course.id)).json()
    review_id = opened["review_id"]

    failed = await _grade(
        client, auth_headers, review_id, card_id=card_id, grade="again"
    )
    assert failed.json()["graded"]["retry_owed"] is True

    resumed = await _status(client, auth_headers, review_id)

    assert resumed.status_code == 200, resumed.text
    body = resumed.json()
    assert body["complete"] is False
    assert body["remaining"] == 1
    assert body["card"]["card_id"] == card_id
    # Second look, counted from the one event in the log.
    assert body["card"]["attempt"] == 2


@pytest.mark.integration
async def test_resume_a_finished_session_reports_complete(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """Reloading after the last card shows a done session, not a stale one."""
    course = await _course(db_session, cards=2)
    await _enroll(db_session, user=user, course=course)
    ids = await _card_ids(db_session)
    opened = (await _open(client, auth_headers, course.id)).json()
    review_id = opened["review_id"]

    for card_id in ids:
        done = await _grade(
            client, auth_headers, review_id, card_id=card_id, grade="good"
        )
    assert done.json()["complete"] is True

    resumed = await _status(client, auth_headers, review_id)

    assert resumed.status_code == 200, resumed.text
    body = resumed.json()
    assert body["complete"] is True
    assert body["card"] is None
    assert body["remaining"] == 0
    assert body["cards_reviewed"] == 2
    assert body["completed_at"] is not None


@pytest.mark.integration
async def test_resume_requires_a_token(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    course = await _course(db_session, cards=1)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()

    response = await client.get(f"{REVIEWS_URL}/{opened['review_id']}")

    assert response.status_code == 401


@pytest.mark.integration
async def test_resume_another_users_session_is_404(
    client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    auth_headers: dict[str, str],
) -> None:
    """Someone else's session is missing, not forbidden -- the read side too."""
    course = await _course(db_session, cards=2)
    await _enroll(db_session, user=user, course=course)
    opened = (await _open(client, auth_headers, course.id)).json()

    await client.post(
        SIGNUP_URL,
        json={
            "username": "bob",
            "email": "bob@example.com",
            "password": "correct horse battery",
        },
    )
    login = await client.post(
        LOGIN_URL,
        json={"email": "bob@example.com", "password": "correct horse battery"},
    )
    bob = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = await _status(client, bob, opened["review_id"])

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
