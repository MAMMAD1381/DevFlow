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
        "— The DevFlow Team"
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
        "— The DevFlow Team"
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
