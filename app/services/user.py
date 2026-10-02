"""User profile business logic."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import user as user_crud
from app.exceptions.base import ConflictError, NotFoundError
from app.models.user import User
from app.schemas.user import UserUpdate
from app.security.password import hash_password


async def get_user(db: AsyncSession, user_id: int) -> User:
    """Fetch a user or raise 404."""
    user = await user_crud.get_user_by_id(db, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user


async def list_users(
    db: AsyncSession,
    *,
    skip: int = 0,
    limit: int = 50,
) -> list[User]:
    return await user_crud.get_users(db, skip=skip, limit=limit)


async def update_user(
    db: AsyncSession,
    user: User,
    payload: UserUpdate,
) -> User:
    """Apply a partial update, rejecting duplicate email or username.

    Raises:
        ConflictError: the new email or username belongs to someone else.
    """
    # exclude_unset so an omitted field is not written over as None.
    changes = payload.model_dump(exclude_unset=True)
    password = changes.pop("password", None)

    new_email = changes.get("email")
    if (
        new_email
        and new_email != user.email
        and await user_crud.get_user_by_email(db, new_email)
    ):
        raise ConflictError("A user with that email already exists.")

    new_username = changes.get("username")
    if (
        new_username
        and new_username != user.username
        and await user_crud.get_user_by_username(db, new_username)
    ):
        raise ConflictError("That username is already taken.")

    updated = await user_crud.update_user(
        db,
        user,
        username=new_username,
        email=new_email,
        password_hash=hash_password(password) if password else None,
    )
    await db.commit()
    await db.refresh(updated)
    return updated


async def delete_user(db: AsyncSession, user: User) -> None:
    """Delete the account; refresh tokens cascade."""
    await user_crud.delete_user(db, user)
    await db.commit()
