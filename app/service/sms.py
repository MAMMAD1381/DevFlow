import logging
from typing import Protocol

import httpx

from app.config import settings
from app.service.notification import send_phone_verification_email

logger = logging.getLogger(__name__)


class SmsDeliveryError(Exception):
    """Raised when an SMS OTP fails to deliver."""

    def __init__(self, message: str, *, permanent: bool = False):
        super().__init__(message)
        self.permanent = permanent


class SmsProvider(Protocol):
    async def send_otp(
        self,
        *,
        phone: str,
        code: str,
        expire_minutes: int,
        email: str | None = None,
        username: str | None = None,
    ) -> bool: ...


class MailpitSmsProvider:
    """Free dev SMS adapter that delivers phone OTPs via Mailpit/SMTP email."""

    async def send_otp(
        self,
        *,
        phone: str,
        code: str,
        expire_minutes: int,
        email: str | None = None,
        username: str | None = None,
    ) -> bool:
        if not email:
            raise SmsDeliveryError(
                "user email is required for mailpit sms delivery", permanent=True
            )

        if settings.environment != "production":
            logger.info(
                "dev sms verification routed to mailpit",
                extra={"phone": phone, "email": email, "code": code},
            )
        else:
            logger.info(
                "sms verification routed to email fallback",
                extra={"phone": phone, "email": email},
            )

        return await send_phone_verification_email(
            email,
            username or "there",
            phone,
            code,
            expire_minutes,
        )


class MelipayamakSmsProvider:
    """Melipayamak REST/Pattern (BaseServiceNumber + bodyId) SMS adapter."""

    async def send_otp(
        self,
        *,
        phone: str,
        code: str,
        expire_minutes: int,
        email: str | None = None,
        username: str | None = None,
    ) -> bool:
        del expire_minutes, email, username
        if (
            not settings.melipayamak_username
            or not settings.melipayamak_password
            or settings.melipayamak_body_id is None
        ):
            raise SmsDeliveryError(
                "melipayamak credentials and body_id must be configured",
                permanent=True,
            )

        payload = {
            "username": settings.melipayamak_username,
            "password": settings.melipayamak_password,
            "text": code,
            "to": phone,
            "bodyId": settings.melipayamak_body_id,
        }

        try:
            async with httpx.AsyncClient(
                timeout=settings.melipayamak_timeout
            ) as client:
                response = await client.post(
                    settings.melipayamak_api_url,
                    json=payload,
                )
        except httpx.RequestError as exc:
            raise SmsDeliveryError(
                f"transient melipayamak request failure: {exc}",
                permanent=False,
            ) from exc

        if response.status_code >= 500:
            raise SmsDeliveryError(
                f"transient melipayamak server error ({response.status_code})",
                permanent=False,
            )
        if response.status_code >= 400:
            raise SmsDeliveryError(
                f"melipayamak rejected request ({response.status_code})",
                permanent=True,
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise SmsDeliveryError(
                "invalid JSON response from melipayamak",
                permanent=False,
            ) from exc

        ret_status = data.get("RetStatus") if isinstance(data, dict) else None
        if ret_status is not None and ret_status != 1:
            detail = (
                data.get("StrRetStatus", "unknown error")
                if isinstance(data, dict)
                else "unknown error"
            )
            raise SmsDeliveryError(
                f"melipayamak delivery rejected (status={ret_status}): {detail}",
                permanent=True,
            )

        logger.info("sms otp sent via melipayamak", extra={"phone": phone})
        return True


def get_sms_provider() -> SmsProvider:
    if settings.sms_provider == "melipayamak":
        return MelipayamakSmsProvider()
    return MailpitSmsProvider()


async def send_phone_verification_otp(
    *,
    phone: str,
    code: str,
    expire_minutes: int,
    email: str | None = None,
    username: str | None = None,
) -> bool:
    provider = get_sms_provider()
    return await provider.send_otp(
        phone=phone,
        code=code,
        expire_minutes=expire_minutes,
        email=email,
        username=username,
    )
