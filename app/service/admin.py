import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import user as user_crud
from app.models.user import User

logger = logging.getLogger(__name__)


async def get_users(db: AsyncSession, admin_user: User, offset: int, limit: int):
    users = await user_crud.get_users(db, offset, limit)
    logger.info("admin requested list of users", extra={"admin_id": admin_user.id})
    return users
