import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.config import settings
from app.service.email_templates import (
    EmailContent,
    render_email_change_verification_email,
    render_login_email,
    render_password_reset_email,
    render_phone_verification_email,
    render_signup_verification_email,
    render_welcome_email,
)

logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    """Raised when an email fails to deliver via SMTP."""

    def __init__(self, message: str, *, permanent: bool = False):
        super().__init__(message)
        self.permanent = permanent


def _validate_header_value(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned or "\r" in cleaned or "\n" in cleaned:
        raise EmailDeliveryError(
            f"invalid email header value for {field_name}", permanent=True
        )
    return cleaned


def _build_message(to_email: str, template: EmailContent) -> EmailMessage:
    recipient = _validate_header_value(to_email, "to")
    if "@" not in recipient:
        raise EmailDeliveryError("invalid recipient email address", permanent=True)
    sender = _validate_header_value(settings.smtp_from_email, "from")
    subject = _validate_header_value(template.subject, "subject")

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(template.text_body)
    msg.add_alternative(template.html_body, subtype="html")
    return msg


def _send_smtp_sync(msg: EmailMessage) -> None:
    host = settings.smtp_host
    if not host:
        raise EmailDeliveryError("smtp_host is not configured", permanent=True)

    try:
        smtp_cls = smtplib.SMTP_SSL if settings.smtp_use_ssl else smtplib.SMTP
        with smtp_cls(
            host, settings.smtp_port, timeout=settings.smtp_timeout
        ) as server:
            if not settings.smtp_use_ssl and settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailDeliveryError(
            f"smtp authentication failed: {exc}", permanent=True
        ) from exc
    except smtplib.SMTPRecipientsRefused as exc:
        codes = [code for code, _ in exc.recipients.values()]
        is_permanent = bool(codes) and all(500 <= code < 600 for code in codes)
        raise EmailDeliveryError(
            f"smtp recipient refused: {exc}", permanent=is_permanent
        ) from exc
    except (smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as exc:
        is_permanent = 500 <= exc.smtp_code < 600
        raise EmailDeliveryError(
            f"smtp rejected message ({exc.smtp_code}): {exc}", permanent=is_permanent
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailDeliveryError(
            f"transient smtp delivery failure: {exc}", permanent=False
        ) from exc


async def send_email(to_email: str, template: EmailContent) -> bool:
    """Build and send an email via SMTP, returning False if skipped in dev."""
    msg = _build_message(to_email, template)

    if not settings.smtp_host:
        if settings.environment == "production":
            raise EmailDeliveryError(
                "SMTP host must be configured in production", permanent=True
            )
        logger.warning(
            "smtp_host not configured; skipping email delivery in development",
            extra={"email": to_email, "subject": template.subject},
        )
        return False

    await asyncio.to_thread(_send_smtp_sync, msg)
    logger.info(
        "email sent",
        extra={"email": to_email, "subject": template.subject},
    )
    return True


async def send_welcome_email(email: str, username: str) -> bool:
    template = render_welcome_email(username)
    return await send_email(email, template)


async def send_login_email(email: str, username: str) -> bool:
    template = render_login_email(username)
    return await send_email(email, template)


async def send_signup_verification_email(
    email: str, username: str, code: str, expire_minutes: int
) -> bool:
    template = render_signup_verification_email(username, code, expire_minutes)
    return await send_email(email, template)


async def send_email_change_verification_email(
    email: str, username: str, code: str, expire_minutes: int
) -> bool:
    template = render_email_change_verification_email(
        username, email, code, expire_minutes
    )
    return await send_email(email, template)


async def send_phone_verification_email(
    email: str, username: str, phone: str, code: str, expire_minutes: int
) -> bool:
    template = render_phone_verification_email(username, phone, code, expire_minutes)
    return await send_email(email, template)


async def send_password_reset_email(
    email: str, username: str, code: str, expire_minutes: int
) -> bool:
    template = render_password_reset_email(username, code, expire_minutes)
    return await send_email(email, template)


async def send_notification_to_user(manager, user_id: int, message: dict):
    """Send a notification to a specific user via WebSocket.

    Business logic layer ? decides who gets what, delegates transport
    to the ConnectionManager.
    """
    await manager.push_notification(user_id, message)
