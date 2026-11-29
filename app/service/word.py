import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import word as word_crud
from app.exceptions.auth import DuplicateValueError
from app.exceptions.common import NotFoundError
from app.exceptions.handlers import is_unique_violation
from app.models.user import User
from app.review.scheduler import next_interval
from app.schemas import word as word_schema
from app.schemas.review import Rating

logger = logging.getLogger(__name__)


async def create_word(
    db: AsyncSession, current_user: User, data: word_schema.WordCreate
):
    user_id = current_user.id
    if await word_crud.get_word_by_word(db, user_id, data.word):
        logger.warning(
            "user tried to add duplicate word",
            extra={"user_id": user_id, "word": data.word},
        )
        raise DuplicateValueError(
            "Word with this word_field already exists for this user"
        )

    try:
        word = await word_crud.create_word(db, **data.model_dump(), user_id=user_id)
    except IntegrityError as exc:
        await db.rollback()
        if is_unique_violation(exc):
            logger.warning(
                "create_word raced on unique (user_id, word) constraint",
                extra={"user_id": user_id, "word": data.word},
            )
            raise DuplicateValueError(
                "Word with this word_field already exists for this user"
            ) from exc
        raise
    logger.info("word created", extra={"user_id": user_id, "word": data.word})
    return word


async def get_my_words(
    db: AsyncSession, query: str | None, offset: int, limit: int, current_user: User
):
    search = (query or "").strip() or None
    words = await word_crud.get_user_words(db, current_user.id, search, offset, limit)
    total = await word_crud.count_user_words(db, current_user.id, search)
    return {"items": words, "total": total, "offset": offset, "limit": limit}


async def get_word(db: AsyncSession, current_user: User, word_id: int):
    word = await word_crud.get_word_by_id(db, current_user.id, word_id)
    if word is None:
        logger.warning(
            "user tried to get word that does not exist",
            extra={"user_id": current_user.id, "word_id": word_id},
        )
        raise NotFoundError("Word with this id does not exist")
    return word


async def update_word(db, current_user, word_id, data):
    user_id = current_user.id
    word = await word_crud.get_word_by_id(db, user_id, word_id)
    if word is None:
        logger.warning(
            "user tried to update word that does not exist, or doesn't belong to them",
            extra={"user_id": user_id, "word_id": word_id},
        )
        raise NotFoundError("word not found")

    updates = {}
    for field in data.model_fields_set:
        updates[field] = getattr(data, field)

    try:
        return await word_crud.update_word(db, word, updates)
    except IntegrityError as exc:
        await db.rollback()
        if is_unique_violation(exc):
            logger.warning(
                "update_word conflicted with existing word for user",
                extra={"user_id": user_id, "word_id": word_id},
            )
            raise DuplicateValueError(
                "Word with this word_field already exists for this user"
            ) from exc
        raise


async def delete_word(db, current_user, word_id):
    word = await word_crud.get_word_by_id(db, current_user.id, word_id)
    if word is None:
        logger.warning(
            "user tried to delete word that does not exist, or doesn't belong to them",
            extra={"user_id": current_user.id, "word_id": word_id},
        )
        raise NotFoundError("word not found")
    return await word_crud.delete_word(db, word)


async def review_word(
    db: AsyncSession,
    current_user: User,
    word_id: int,
    rating: Rating,
):
    user_id = current_user.id
    word = await word_crud.get_word_by_id(db, user_id, word_id)
    if word is None:
        logger.warning(
            "user tried to review word that does not exist, or doesn't belong to them",
            extra={"user_id": user_id, "word_id": word_id},
        )
        raise NotFoundError("Word with this id does not exist")

    new_interval = next_interval(word.interval_days, rating)
    next_review = datetime.now(UTC) + timedelta(days=new_interval)

    interval_before = word.interval_days
    target_word_id = word.id

    try:
        await word_crud.update_review_state(
            db, word, new_interval, next_review, commit=False
        )
        await word_crud.create_review(
            db,
            word_id=target_word_id,
            user_id=user_id,
            rating=rating,
            interval_before=interval_before,
            interval_after=new_interval,
            commit=False,
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    logger.info(
        "word reviewed",
        extra={"user_id": user_id, "word_id": word_id, "rating": rating},
    )

    return {
        "word_id": target_word_id,
        "rating": rating,
        "new_interval_days": new_interval,
        "next_review_at": next_review,
    }


async def get_due_words(
    db: AsyncSession,
    current_user: User,
    offset: int = 0,
    limit: int = 20,
):
    now = datetime.now(UTC)
    words = await word_crud.get_due_words(
        db, current_user.id, now, offset=offset, limit=limit
    )
    total = await word_crud.count_due_words(db, current_user.id, now)
    return {"items": words, "total": total, "offset": offset, "limit": limit}


async def get_review_history(
    db: AsyncSession,
    current_user: User,
    word_id: int,
    offset: int = 0,
    limit: int = 20,
):
    word = await word_crud.get_word_by_id(db, current_user.id, word_id)
    if word is None:
        logger.warning(
            "user tried to get review history for non-existent word",
            extra={"user_id": current_user.id, "word_id": word_id},
        )
        raise NotFoundError("Word with this id does not exist")
    reviews = await word_crud.get_reviews_for_word(
        db, user_id=current_user.id, word_id=word_id, offset=offset, limit=limit
    )
    total = await word_crud.count_reviews_for_word(
        db, user_id=current_user.id, word_id=word_id
    )
    return {"items": reviews, "total": total, "offset": offset, "limit": limit}
