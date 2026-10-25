import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import user as user_crud

logger = logging.getLogger(__name__)

async def get_users(db: AsyncSession, offset: int, limit: int):
    return await user_crud.get_users(db, offset, limit)