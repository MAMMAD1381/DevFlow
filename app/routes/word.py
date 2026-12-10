from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from pydantic import AfterValidator
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps.auth import get_current_user
from app.models.user import User
from app.schemas.review import (
    ReviewCreate,
    ReviewHistoryPaginatedResponse,
    ReviewResponse,
)
from app.schemas.word import (
    DueWordPaginatedResponse,
    WordCreate,
    WordPaginatedResponse,
    WordResponse,
    WordUpdate,
    reject_nul_bytes,
)
from app.service import word as word_service

PG_INT32_MAX = 2_147_483_647

router = APIRouter(prefix="/words", tags=["word"])


@router.post("", response_model=WordResponse, status_code=201)
async def create_word(
    data: Annotated[WordCreate, "word details"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await word_service.create_word(db, current_user, data)


@router.get("", response_model=WordPaginatedResponse)
async def get_words(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    q: Annotated[
        str | None,
        Query(max_length=100),
        AfterValidator(reject_nul_bytes),
        "query",
    ] = None,
    offset: Annotated[int, Query(ge=0, le=PG_INT32_MAX), "offset"] = 0,
    limit: Annotated[int, Query(ge=1, le=100), "limit"] = 20,
):
    return await word_service.get_my_words(db, q, offset, limit, current_user)


@router.get("/due", response_model=DueWordPaginatedResponse)
async def get_due_words(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    offset: Annotated[int, Query(ge=0, le=PG_INT32_MAX), "offset"] = 0,
    limit: Annotated[int, Query(ge=1, le=100), "limit"] = 20,
):
    return await word_service.get_due_words(db, current_user, offset, limit)


@router.post("/{word_id}/review", response_model=ReviewResponse)
async def review_word(
    word_id: Annotated[int, Path(ge=1, le=PG_INT32_MAX), "word id"],
    data: Annotated[ReviewCreate, "review rating"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await word_service.review_word(db, current_user, word_id, data.rating)


@router.get("/{word_id}", response_model=WordResponse)
async def get_word(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    word_id: Annotated[int, Path(ge=1, le=PG_INT32_MAX), "word id"],
):
    return await word_service.get_word(db, current_user, word_id)


@router.get("/{word_id}/reviews", response_model=ReviewHistoryPaginatedResponse)
async def get_review_history(
    word_id: Annotated[int, Path(ge=1, le=PG_INT32_MAX), "word id"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    offset: Annotated[int, Query(ge=0, le=PG_INT32_MAX), "offset"] = 0,
    limit: Annotated[int, Query(ge=1, le=100), "limit"] = 20,
):
    return await word_service.get_review_history(
        db, current_user, word_id, offset, limit
    )


@router.patch("/{word_id}", response_model=WordResponse)
async def update_word(
    word_id: Annotated[int, Path(ge=1, le=PG_INT32_MAX), "word id"],
    data: Annotated[WordUpdate, "updated word details"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await word_service.update_word(db, current_user, word_id, data)


@router.delete("/{word_id}", status_code=204)
async def delete_word(
    word_id: Annotated[int, Path(ge=1, le=PG_INT32_MAX), "word id"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await word_service.delete_word(db, current_user, word_id)
