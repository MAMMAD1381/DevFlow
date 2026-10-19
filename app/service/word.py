from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import word as word_crud
from app.exceptions.auth import DuplicateValueError
from app.models.user import User
from app.schemas import word as word_schema


async def create_word(db: AsyncSession, current_user: User, data: word_schema.WordCreate):
    if await word_crud.get_word_by_word(db, current_user.id, data.word):
        raise DuplicateValueError('Word with this word_field already exists for this user')

    return await word_crud.create_word(db, **data.model_dump(), user_id=current_user.id)

async def get_my_words(db: AsyncSession, current_user: User):
    return await word_crud.get_user_words(db, current_user.id)