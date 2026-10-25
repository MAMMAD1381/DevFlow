from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.user import get_user_by_id
from app.database import get_db
from app.exceptions.auth import InvalidCredentialsError, NotAuthorizedError
from app.models.user import User
from app.security.jwt import decode_access_token

security = HTTPBearer()


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise InvalidCredentialsError('validating credentials failed')

    user = await get_user_by_id(db, user_id=user_id)
    if user is None:
        raise InvalidCredentialsError('validating credentials failed')

    return user

async def get_admin_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise InvalidCredentialsError('validating credentials failed')

    user = await get_user_by_id(db, user_id=user_id)
    if user is None:
        raise InvalidCredentialsError('validating credentials failed')

    if user.role != "admin":
        raise NotAuthorizedError('use is not authorized for this endpoint')

    return user
