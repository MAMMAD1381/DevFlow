"""Reusable FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.user import get_user_by_id
from app.database import get_db
from app.exceptions.auth import InactiveUserError, InvalidTokenError
from app.models.user import User
from app.security.jwt import decode_access_token
from app.security.scheme import bearer_scheme

DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    # HTTPBearer yields the whole credentials object, not a bare string.
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User:
    """Resolve the bearer token to an active user, or raise a 401.

    Raises:
        InvalidTokenError: token missing, malformed, expired, or its subject
            no longer exists.
        InactiveUserError: the account has been deactivated.
    """
    if credentials is None or not credentials.credentials:
        raise InvalidTokenError()

    payload = decode_access_token(credentials.credentials)
    user = await get_user_by_id(db, payload["sub"])

    if user is None:
        raise InvalidTokenError()

    if not user.is_active:
        raise InactiveUserError()

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
