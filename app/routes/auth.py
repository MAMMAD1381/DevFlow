from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.token_schema import (
    OAuthExchangeRequest,
    RefreshRequest,
    TokenResponse,
)
from app.schemas.user import (
    SignupPendingResponse,
    SignupResendRequest,
    SignupVerifyRequest,
    UserCreate,
    UserLogin,
)
from app.service import auth, oauth, user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=SignupPendingResponse, status_code=202)
async def signup(
    user_details: Annotated[UserCreate, "user details"],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await user.signup(db, user_details)


@router.post("/signup/verify", response_model=TokenResponse)
async def verify_signup(
    verify_details: SignupVerifyRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await user.verify_signup(db, verify_details)


@router.post("/signup/resend", response_model=SignupPendingResponse, status_code=202)
async def resend_signup(
    resend_details: SignupResendRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await user.resend_signup_otp(db, resend_details)


@router.post("/login", response_model=TokenResponse)
async def login(
    user_credentials: Annotated[UserLogin, "user credentials"],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await user.login(db, user_credentials)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    refresh_request: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await auth.refresh_tokens(db, refresh_request.refresh_token)


@router.post("/logout", status_code=204)
async def logout(
    refresh_request: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await auth.logout(db, refresh_request.refresh_token)


@router.get("/google/login", status_code=302)
async def google_login():
    auth_url = await oauth.start_google_login()
    return RedirectResponse(url=auth_url, status_code=302)


@router.get("/google/callback", status_code=302)
async def google_callback(
    db: Annotated[AsyncSession, Depends(get_db)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    redirect_url = await oauth.handle_google_callback(
        db, code=code, state=state, error=error
    )
    return RedirectResponse(url=redirect_url, status_code=302)


@router.post("/google/exchange", response_model=TokenResponse)
async def google_exchange(
    payload: OAuthExchangeRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await oauth.exchange_google_code(db, payload.code)
