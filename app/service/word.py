from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import word as word_crud
from app.exceptions.auth import DuplicateValueError
from app.exceptions.common import NotFoundError
from app.models.user import User
from app.review.scheduler import next_interval
from app.schemas import word as word_schema
from app.schemas.review import Rating


async def create_word(db: AsyncSession, current_user: User, data: word_schema.WordCreate):
    if await word_crud.get_word_by_word(db, current_user.id, data.word):
        raise DuplicateValueError('Word with this word_field already exists for this user')

    return await word_crud.create_word(db, **data.model_dump(), user_id=current_user.id)

async def get_my_words(db: AsyncSession, query: str | None, offset: int, limit: int, current_user: User):
    search = (query or "").strip() or None
    return await word_crud.get_user_words(db, current_user.id, search, offset, limit)

async def get_word(db: AsyncSession, current_user: User, word_id: int):
    word = await word_crud.get_word_by_id(db, current_user.id, word_id)
    if word is None:
        raise NotFoundError('Word with this id does not exist')
    return word

async def update_word(db, current_user, word_id, data):
    word = await word_crud.get_word_by_id(db, current_user.id, word_id)
    if word is None:
        raise NotFoundError("word not found")
    return await word_crud.update_word(db, word, data)

async def delete_word(db, current_user, word_id):
    word = await word_crud.get_word_by_id(db, current_user.id, word_id)
    if word is None:
        raise NotFoundError("word not found")
    return await word_crud.delete_word(db, word)


async def review_word(
    db: AsyncSession,
    current_user: User,
    word_id: int,
    rating: Rating,
):
    word = await word_crud.get_word_by_id(db, current_user.id, word_id)
    if word is None:
        raise NotFoundError("Word with this id does not exist")

    new_interval = next_interval(word.interval_days, rating)
    next_review = datetime.now(UTC) + timedelta(days=new_interval)

    await word_crud.update_review_state(db, word, new_interval, next_review)

    return {
        "word_id": word.id,
        "rating": rating,
        "new_interval_days": new_interval,
        "next_review_at": next_review,
    }


async def get_due_words(db: AsyncSession, current_user: User):
    now = datetime.now(UTC)
    return await word_crud.get_due_words(db, current_user.id, now)
