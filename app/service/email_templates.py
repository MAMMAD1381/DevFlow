from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape


@dataclass(frozen=True)
class EmailContent:
    subject: str
    text_body: str
    html_body: str


def render_welcome_email(username: str) -> EmailContent:
    safe_name = escape(username)
    subject = "Welcome to DevFlow!"
    text_body = (
        f"Hi {username},\n\n"
        "Welcome to DevFlow! Your account is ready and you can start adding "
        "vocabulary words and scheduling spaced-repetition reviews.\n\n"
        "? The DevFlow Team"
    )
    html_body = (
        "<!doctype html>"
        "<html><body>"
        f"<h2>Welcome to DevFlow, {safe_name}!</h2>"
        "<p>Your account is ready. You can start adding vocabulary words and "
        "scheduling spaced-repetition reviews.</p>"
        "<p>&mdash; The DevFlow Team</p>"
        "</body></html>"
    )
    return EmailContent(subject=subject, text_body=text_body, html_body=html_body)


def render_login_email(
    username: str, logged_in_at: datetime | None = None
) -> EmailContent:
    timestamp = (logged_in_at or datetime.now(UTC)).strftime("%Y-%m-%d %H:%M:%S UTC")
    safe_name = escape(username)
    subject = "New login to your DevFlow account"
    text_body = (
        f"Hi {username},\n\n"
        f"A new login to your DevFlow account was recorded at {timestamp}.\n"
        "If this wasn't you, please change your password immediately.\n\n"
        "? The DevFlow Team"
    )
    html_body = (
        "<!doctype html>"
        "<html><body>"
        "<h2>New login detected</h2>"
        f"<p>Hi {safe_name},</p>"
        f"<p>A new login to your DevFlow account was recorded at "
        f"<strong>{escape(timestamp)}</strong>.</p>"
        "<p>If this wasn't you, please change your password immediately.</p>"
        "<p>&mdash; The DevFlow Team</p>"
        "</body></html>"
    )
    return EmailContent(subject=subject, text_body=text_body, html_body=html_body)


def render_signup_verification_email(
    username: str, code: str, expire_minutes: int
) -> EmailContent:
    safe_name = escape(username)
    safe_code = escape(code)
    subject = "Verify your DevFlow email address"
    text_body = (
        f"Hi {username},\n\n"
        f"Your DevFlow verification code is: {code}\n\n"
        f"This code expires in {expire_minutes} minutes. "
        "Enter it on the signup screen to finish creating your account.\n\n"
        "If you did not request this, you can safely ignore this email.\n\n"
        "? The DevFlow Team"
    )
    html_body = (
        "<!doctype html>"
        "<html><body>"
        "<h2>Verify your email address</h2>"
        f"<p>Hi {safe_name},</p>"
        "<p>Enter this 6-digit code to finish creating your DevFlow account:</p>"
        f'<p style="font-size:24px;font-weight:bold;letter-spacing:4px;">{safe_code}</p>'
        f"<p>This code expires in {expire_minutes} minutes.</p>"
        "<p>If you did not request this, you can safely ignore this email.</p>"
        "<p>&mdash; The DevFlow Team</p>"
        "</body></html>"
    )
    return EmailContent(subject=subject, text_body=text_body, html_body=html_body)


def render_email_change_verification_email(
    username: str, new_email: str, code: str, expire_minutes: int
) -> EmailContent:
    safe_name = escape(username)
    safe_email = escape(new_email)
    safe_code = escape(code)
    subject = "Confirm your new DevFlow email address"
    text_body = (
        f"Hi {username},\n\n"
        f"We received a request to change your DevFlow email address to {new_email}.\n"
        f"Your verification code is: {code}\n\n"
        f"This code expires in {expire_minutes} minutes.\n"
        "If you did not request this change, ignore this email and secure your account.\n\n"
        "? The DevFlow Team"
    )
    html_body = (
        "<!doctype html>"
        "<html><body>"
        "<h2>Confirm your new email address</h2>"
        f"<p>Hi {safe_name},</p>"
        f"<p>We received a request to change your DevFlow email address to "
        f"<strong>{safe_email}</strong>.</p>"
        "<p>Enter this 6-digit verification code in your profile settings:</p>"
        f'<p style="font-size:24px;font-weight:bold;letter-spacing:4px;">{safe_code}</p>'
        f"<p>This code expires in {expire_minutes} minutes.</p>"
        "<p>If you did not request this change, ignore this email.</p>"
        "<p>&mdash; The DevFlow Team</p>"
        "</body></html>"
    )
    return EmailContent(subject=subject, text_body=text_body, html_body=html_body)


def render_phone_verification_email(
    username: str, phone: str, code: str, expire_minutes: int
) -> EmailContent:
    safe_name = escape(username)
    safe_phone = escape(phone)
    safe_code = escape(code)
    subject = "Verify your DevFlow phone number"
    text_body = (
        f"Hi {username},\n\n"
        f"Your DevFlow verification code for phone number {phone} is: {code}\n\n"
        f"This code expires in {expire_minutes} minutes. "
        "Enter it in your profile settings to verify your phone number.\n\n"
        "If you did not request this, you can safely ignore this email.\n\n"
        "? The DevFlow Team"
    )
    html_body = (
        "<!doctype html>"
        "<html><body>"
        "<h2>Verify your phone number</h2>"
        f"<p>Hi {safe_name},</p>"
        f"<p>Enter this 6-digit code to verify phone number <strong>{safe_phone}</strong>:</p>"
        f'<p style="font-size:24px;font-weight:bold;letter-spacing:4px;">{safe_code}</p>'
        f"<p>This code expires in {expire_minutes} minutes.</p>"
        "<p>If you did not request this, you can safely ignore this email.</p>"
        "<p>&mdash; The DevFlow Team</p>"
        "</body></html>"
    )
    return EmailContent(subject=subject, text_body=text_body, html_body=html_body)


def render_password_reset_email(
    username: str, code: str, expire_minutes: int
) -> EmailContent:
    safe_name = escape(username)
    safe_code = escape(code)
    subject = "Reset your DevFlow password"
    text_body = (
        f"Hi {username},\n\n"
        f"We received a request to reset your DevFlow password.\n"
        f"Your password reset code is: {code}\n\n"
        f"This code expires in {expire_minutes} minutes.\n"
        "If you did not request a password reset, you can safely ignore this email.\n\n"
        "? The DevFlow Team"
    )
    html_body = (
        "<!doctype html>"
        "<html><body>"
        "<h2>Reset your password</h2>"
        f"<p>Hi {safe_name},</p>"
        "<p>We received a request to reset your DevFlow password.</p>"
        "<p>Enter this 6-digit code to choose a new password:</p>"
        f'<p style="font-size:24px;font-weight:bold;letter-spacing:4px;">{safe_code}</p>'
        f"<p>This code expires in {expire_minutes} minutes.</p>"
        "<p>If you did not request a password reset, you can safely ignore this email.</p>"
        "<p>&mdash; The DevFlow Team</p>"
        "</body></html>"
    )
    return EmailContent(subject=subject, text_body=text_body, html_body=html_body)
