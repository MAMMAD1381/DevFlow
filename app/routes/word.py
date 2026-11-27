from typing import Annotated

from fastapi import APIRouter, Depends, Query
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
)
from app.service import word as word_service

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
    q: Annotated[str | None, Query(max_length=100), "query"] = None,
    offset: Annotated[int, Query(ge=0), "offset"] = 0,
    limit: Annotated[int, Query(ge=1, le=100), "limit"] = 20,
):
    return await word_service.get_my_words(db, q, offset, limit, current_user)

@router.get("/due", response_model=DueWordPaginatedResponse)
async def get_due_words(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    offset: Annotated[int, Query(ge=0), "offset"] = 0,
    limit: Annotated[int, Query(ge=1, le=100), "limit"] = 20,
):
    return await word_service.get_due_words(db, current_user, offset, limit)

@router.post("/{word_id}/review", response_model=ReviewResponse)
async def review_word(
    word_id: int,
    data: Annotated[ReviewCreate, "review rating"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await word_service.review_word(db, current_user, word_id, data.rating)

@router.get("/{word_id}", response_model=WordResponse)
async def get_word(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    word_id: int
):
    return await word_service.get_word(db, current_user, word_id)


@router.get("/{word_id}/reviews", response_model=ReviewHistoryPaginatedResponse)
async def get_review_history(
    word_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    offset: Annotated[int, Query(ge=0), "offset"] = 0,
    limit: Annotated[int, Query(ge=1, le=100), "limit"] = 20,
):
    return await word_service.get_review_history(
        db, current_user, word_id, offset, limit
    )

@router.patch("/{word_id}", response_model=WordResponse)
async def update_word(
    word_id: int,
    data: Annotated[WordUpdate, "updated word details"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await word_service.update_word(db, current_user, word_id, data)

@router.delete("/{word_id}", status_code=204)
async def delete_word( 
    word_id: int,
    current_user: Annotated[User, Depends(get_current_user)], 
                      db: Annotated[AsyncSession, Depends(get_db)]):
    await word_service.delete_word(db, current_user, word_id)