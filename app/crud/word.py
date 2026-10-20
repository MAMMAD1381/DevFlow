from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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


async def get_user_words(
    db: AsyncSession,
    user_id: int,
    skip: int = 0,
    limit: int = 100,
) -> list[Word_model]:
    statement = select(Word_model).where(Word_model.user_id == user_id).offset(skip).limit(limit).order_by(Word_model.created_at.desc())

    result = await db.execute(statement)

    return list(result.scalars().all())


# async def get_user_word(
#     db: AsyncSession,
#     user_id: int,
#     word_id: int,
# ) -> Word_model | None:
#     statement = select(Word_model).where(Word_model.user_id == user_id, Word_model.id == word_id)

#     result = await db.execute(statement)

#     return result.scalar_one_or_none()