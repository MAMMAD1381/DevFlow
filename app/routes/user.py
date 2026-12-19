from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps.auth import get_current_user
from app.models.user import User
from app.schemas.user import (
    EmailChangeSendOtpRequest,
    EmailChangeVerifyRequest,
    OtpSentResponse,
    PhoneSendOtpRequest,
    PhoneVerifyRequest,
    UserResponse,
    UserUpdate,
)
from app.service import user

router = APIRouter(prefix="/users", tags=["user"])


@router.get("/me", response_model=UserResponse)
async def me(current_user: Annotated[User, Depends(get_current_user)]):
    return current_user


@router.patch("/me", response_model=UserResponse)
async def update_me(
    update_info: Annotated[UserUpdate, "user details"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await user.update_user(db, update_info, current_user)


@router.post("/me/email/send-otp", response_model=OtpSentResponse, status_code=202)
async def send_email_change_otp(
    payload: EmailChangeSendOtpRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await user.request_email_change(db, current_user, payload)


@router.post("/me/email/verify", response_model=UserResponse)
async def verify_email_change_otp(
    payload: EmailChangeVerifyRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await user.verify_email_change(db, current_user, payload)


@router.post("/me/phone/send-otp", response_model=OtpSentResponse, status_code=202)
async def send_phone_verification_otp(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[PhoneSendOtpRequest | None, Body()] = None,
):
    return await user.request_phone_verification(db, current_user, payload)


@router.post("/me/phone/verify", response_model=UserResponse)
async def verify_phone_otp(
    payload: PhoneVerifyRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await user.verify_phone(db, current_user, payload)


@router.delete("/me", status_code=204)
async def delete_me(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    user_id = current_user.id
    await user.delete_user(db, current_user)
    manager = getattr(request.app.state, "manager", None)
    if manager is not None:
        await manager.disconnect_user(user_id, code=4001)
