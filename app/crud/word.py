from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.review_word import WordReview as WordReview_model
from app.models.word import Word as Word_model


async def create_word(
    db: AsyncSession,
    *,
    word: str,
    meaning: str,
    example_sentence: str | None,
    user_id: int
) -> Word_model:
    new_word = Word_model(
        word=word,
        meaning=meaning,
        example_sentence=example_sentence,
        user_id=user_id,
        )


    db.add(new_word)
    await db.commit()
    await db.refresh(new_word)

    return new_word

async def get_word_by_id(
    db: AsyncSession,
    user_id: int,
    word_id: int,
) -> Word_model | None:
    statement = select(Word_model).where(Word_model.user_id == user_id, Word_model.id == word_id)

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def get_word_by_word(
    db: AsyncSession,
    user_id: int,
    word: str,
) -> Word_model | None:
    statement = select(Word_model).where(Word_model.user_id == user_id, Word_model.word == word)

    result = await db.execute(statement)

    return result.scalar_one_or_none()


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def get_user_words(
    db: AsyncSession,
    user_id: int,
    search: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> list[Word_model]:
    statement = select(Word_model).where(
        Word_model.user_id == user_id
    )

    if search:
        search_pattern = f"%{_escape_like(search)}%"
        statement = statement.where(
            or_(
                Word_model.word.ilike(search_pattern, escape="\\"),
                Word_model.meaning.ilike(search_pattern, escape="\\"),
            )
        )

    statement = (
        statement
        .order_by(Word_model.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    result = await db.execute(statement)

    return list(result.scalars().all())


async def count_user_words(
    db: AsyncSession,
    user_id: int,
    search: str | None = None,
) -> int:
    statement = select(func.count(Word_model.id)).where(
        Word_model.user_id == user_id
    )

    if search:
        search_pattern = f"%{_escape_like(search)}%"
        statement = statement.where(
            or_(
                Word_model.word.ilike(search_pattern, escape="\\"),
                Word_model.meaning.ilike(search_pattern, escape="\\"),
            )
        )

    result = await db.execute(statement)
    return result.scalar_one()


async def update_word(
    db: AsyncSession,
    word: Word_model,
    updates: dict,
) -> Word_model:
    for field_name, value in updates.items():
        setattr(word, field_name, value)

    await db.commit()
    await db.refresh(word)
    return word

async def delete_word(db: AsyncSession, word: Word_model) -> None:
    await db.delete(word)
    await db.commit()


async def update_review_state(
    db: AsyncSession,
    word: Word_model,
    interval_days: int,
    next_review_at: datetime | None,
    *,
    commit: bool = True,
) -> Word_model:
    word.interval_days = interval_days
    word.next_review_at = next_review_at
    if commit:
        await db.commit()
        await db.refresh(word)
    else:
        await db.flush()
    return word


async def get_due_words(
    db: AsyncSession,
    user_id: int,
    now: datetime,
    offset: int = 0,
    limit: int = 20,
) -> list[Word_model]:
    statement = (
        select(Word_model)
        .where(
            Word_model.user_id == user_id,
            (Word_model.next_review_at.is_(None)) | (Word_model.next_review_at <= now),
        )
        .order_by(Word_model.next_review_at.asc(), Word_model.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    result = await db.execute(statement)
    return list(result.scalars().all())


async def count_due_words(
    db: AsyncSession,
    user_id: int,
    now: datetime,
) -> int:
    statement = select(func.count(Word_model.id)).where(
        Word_model.user_id == user_id,
        (Word_model.next_review_at.is_(None)) | (Word_model.next_review_at <= now),
    )
    result = await db.execute(statement)
    return result.scalar_one()


async def get_reviews_for_word(
    db: AsyncSession,
    *,
    user_id: int,
    word_id: int,
    offset: int = 0,
    limit: int = 20,
) -> list[WordReview_model]:
    statement = (
        select(WordReview_model)
        .where(WordReview_model.user_id == user_id, WordReview_model.word_id == word_id)
        .order_by(WordReview_model.reviewed_at.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(statement)
    return list(result.scalars().all())


async def count_reviews_for_word(
    db: AsyncSession,
    *,
    user_id: int,
    word_id: int,
) -> int:
    statement = select(func.count(WordReview_model.id)).where(
        WordReview_model.user_id == user_id,
        WordReview_model.word_id == word_id,
    )
    result = await db.execute(statement)
    return result.scalar_one()

async def create_review(
    db: AsyncSession,
    *,
    word_id: int,
    user_id: int,
    rating: str,
    interval_before: int,
    interval_after: int,
    commit: bool = True,
) -> WordReview_model:
    review = WordReview_model(
        word_id=word_id,
        user_id=user_id,
        rating=rating,
        interval_before=interval_before,
        interval_after=interval_after,
    )
    db.add(review)
    if commit:
        await db.commit()
        await db.refresh(review)
    else:
        await db.flush()
    return review
