from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.oauth_account import OAuthAccount


async def get_oauth_account(
    db: AsyncSession,
    *,
    provider: str,
    provider_subject: str,
) -> OAuthAccount | None:
    statement = select(OAuthAccount).where(
        OAuthAccount.provider == provider,
        OAuthAccount.provider_subject == provider_subject,
    )
    result = await db.execute(statement)
    return result.scalar_one_or_none()


async def create_oauth_account(
    db: AsyncSession,
    *,
    user_id: int,
    provider: str,
    provider_subject: str,
    commit: bool = True,
) -> OAuthAccount:
    account = OAuthAccount(
        user_id=user_id,
        provider=provider,
        provider_subject=provider_subject,
    )
    db.add(account)
    if commit:
        await db.commit()
        await db.refresh(account)
    else:
        await db.flush()
    return account
