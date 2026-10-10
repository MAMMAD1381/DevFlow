"""Review endpoints: open a session, then grade the card it is showing."""

from typing import Annotated

from fastapi import APIRouter, Path, Response, status

from app.schemas.review import (
    AnswerSubmit,
    GradeResponse,
    ReviewSessionResponse,
    ReviewStartRequest,
)
from app.security.dependencies import CurrentUser, DbSession
from app.services import review as review_service

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.post(
    "",
    response_model=ReviewSessionResponse,
    summary="Open a review session over whatever is due",
)
async def open_review(
    payload: ReviewStartRequest,
    response: Response,
    db: DbSession,
    user: CurrentUser,
) -> ReviewSessionResponse:
    session = await review_service.start_review(
        db, user_id=user.id, course_id=payload.course_id
    )
    # 201 only when a row was actually written: "nothing due" created nothing.
    response.status_code = (
        status.HTTP_201_CREATED if session.review_id is not None else status.HTTP_200_OK
    )
    return session


@router.post(
    "/{review_id}/cards",
    response_model=GradeResponse,
    summary="Grade the card this session is showing",
)
async def submit_grade(
    review_id: Annotated[int, Path(description="Review session id", ge=1)],
    payload: AnswerSubmit,
    db: DbSession,
    user: CurrentUser,
) -> GradeResponse:
    return await review_service.submit_answer(
        db, user_id=user.id, review_id=review_id, payload=payload
    )
