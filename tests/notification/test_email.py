import smtplib
from datetime import UTC, datetime

import pytest

from app.config import settings
from app.service import notification
from app.service.email_templates import (
    render_email_change_verification_email,
    render_login_email,
    render_password_reset_email,
    render_phone_verification_email,
    render_signup_verification_email,
    render_welcome_email,
)
from app.service.notification import (
    EmailDeliveryError,
    send_email_change_verification_email,
    send_login_email,
    send_password_reset_email,
    send_phone_verification_email,
    send_signup_verification_email,
    send_welcome_email,
)


def test_render_welcome_email_escapes_html():
    content = render_welcome_email("<script>alert(1)</script>")

    assert content.subject == "Welcome to DevFlow!"
    assert "<script>" not in content.html_body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content.html_body
    assert "Welcome to DevFlow" in content.text_body


def test_render_login_email_includes_timestamp():
    when = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)
    content = render_login_email("ali<b>", logged_in_at=when)

    assert "2026-11-27 12:00:00 UTC" in content.text_body
    assert "2026-11-27 12:00:00 UTC" in content.html_body
    assert "ali&lt;b&gt;" in content.html_body


def test_render_signup_verification_email_escapes_html_and_includes_otp():
    content = render_signup_verification_email("ali<b>", "123456", 15)

    assert "verify" in content.subject.lower()
    assert "verification code" in content.text_body.lower()
    assert "123456" in content.text_body
    assert "15 minutes" in content.text_body
    assert "123456" in content.html_body
    assert "ali&lt;b&gt;" in content.html_body


def test_render_email_change_verification_email_escapes_html_and_includes_otp():
    content = render_email_change_verification_email(
        "ali<b>", "new<bad>@example.com", "654321", 10
    )

    assert "confirm" in content.subject.lower()
    assert "654321" in content.text_body
    assert "10 minutes" in content.text_body
    assert "ali&lt;b&gt;" in content.html_body
    assert "new&lt;bad&gt;@example.com" in content.html_body


def test_render_phone_verification_email_escapes_html_and_includes_otp():
    content = render_phone_verification_email("ali<b>", "09123456789", "778899", 12)

    assert "phone" in content.subject.lower()
    assert "09123456789" in content.text_body
    assert "778899" in content.text_body
    assert "12 minutes" in content.text_body
    assert "09123456789" in content.html_body
    assert "ali&lt;b&gt;" in content.html_body


def test_render_password_reset_email_escapes_html_and_includes_otp():
    content = render_password_reset_email("ali<b>", "998877", 15)

    assert "reset" in content.subject.lower()
    assert "998877" in content.text_body
    assert "15 minutes" in content.text_body
    assert "998877" in content.html_body
    assert "ali&lt;b&gt;" in content.html_body


async def test_send_email_skips_in_development_without_smtp_host(monkeypatch, caplog):
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "environment", "development")

    with caplog.at_level("WARNING"):
        delivered = await send_welcome_email("ali@example.com", "ali")

    assert delivered is False
    assert "skipping email delivery" in caplog.text


async def test_send_email_raises_permanent_in_production_without_smtp_host(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(settings, "environment", "production")

    with pytest.raises(EmailDeliveryError) as exc_info:
        await send_login_email("ali@example.com", "ali")

    assert exc_info.value.permanent is True


async def test_send_email_rejects_header_injection(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")

    with pytest.raises(EmailDeliveryError) as exc_info:
        await send_welcome_email("ali@example.com\r\nBcc: evil@example.com", "ali")

    assert exc_info.value.permanent is True


async def test_send_welcome_email_delivers_mime_message_via_smtp(monkeypatch):
    sent = []

    class _FakeSMTP:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port
            self.timeout = timeout
            self.tls_started = False
            self.logged_in = None

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            self.tls_started = True

        def login(self, user, password):
            self.logged_in = (user, password)

        def send_message(self, msg):
            sent.append((self, msg))

    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_user", "mailer")
    monkeypatch.setattr(settings, "smtp_password", "secret")
    monkeypatch.setattr(settings, "smtp_from_email", "noreply@devflow.local")
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    monkeypatch.setattr(settings, "smtp_use_ssl", False)
    monkeypatch.setattr(notification.smtplib, "SMTP", _FakeSMTP)

    delivered = await send_welcome_email("ali@example.com", "ali")

    assert delivered is True
    assert len(sent) == 1
    client_instance, msg = sent[0]
    assert client_instance.host == "smtp.example.com"
    assert client_instance.port == 587
    assert client_instance.tls_started is True
    assert client_instance.logged_in == ("mailer", "secret")
    assert msg["From"] == "noreply@devflow.local"
    assert msg["To"] == "ali@example.com"
    assert msg["Subject"] == "Welcome to DevFlow!"
    assert "Welcome to DevFlow" in msg.get_body(preferencelist=("plain",)).get_content()
    assert "<h2>Welcome to DevFlow, ali!</h2>" in (
        msg.get_body(preferencelist=("html",)).get_content()
    )


@pytest.mark.parametrize(
    ("error", "expected_permanent"),
    [
        (OSError("connection timed out"), False),
        (smtplib.SMTPAuthenticationError(535, b"auth failed"), True),
        (
            smtplib.SMTPRecipientsRefused({"bad@example.com": (550, b"no such user")}),
            True,
        ),
        (
            smtplib.SMTPRecipientsRefused({"temp@example.com": (451, b"try again")}),
            False,
        ),
    ],
)
async def test_send_email_maps_smtp_errors_to_transient_or_permanent(
    monkeypatch, error, expected_permanent
):
    class _FailingSMTP:
        def __init__(self, host, port, timeout=10):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            pass

        def send_message(self, msg):
            raise error

    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_user", None)
    monkeypatch.setattr(settings, "smtp_password", None)
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    monkeypatch.setattr(settings, "smtp_use_ssl", False)
    monkeypatch.setattr(notification.smtplib, "SMTP", _FailingSMTP)

    with pytest.raises(EmailDeliveryError) as exc_info:
        await send_login_email("ali@example.com", "ali")

    assert exc_info.value.permanent is expected_permanent


async def test_send_verification_emails_deliver_via_smtp(monkeypatch):
    sent = []

    class _FakeSMTP:
        def __init__(self, host, port, timeout=10):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def send_message(self, msg):
            sent.append(msg)

    monkeypatch.setattr(settings, "smtp_host", "mailpit")
    monkeypatch.setattr(settings, "smtp_port", 1025)
    monkeypatch.setattr(settings, "smtp_user", None)
    monkeypatch.setattr(settings, "smtp_password", None)
    monkeypatch.setattr(settings, "smtp_from_email", "noreply@devflow.local")
    monkeypatch.setattr(settings, "smtp_use_tls", False)
    monkeypatch.setattr(settings, "smtp_use_ssl", False)
    monkeypatch.setattr(notification.smtplib, "SMTP", _FakeSMTP)

    assert (
        await send_signup_verification_email("ali@example.com", "ali", "112233", 15)
        is True
    )
    assert (
        await send_email_change_verification_email(
            "newali@example.com", "ali", "445566", 15
        )
        is True
    )
    assert (
        await send_phone_verification_email(
            "ali@example.com", "ali", "09123456789", "778899", 15
        )
        is True
    )

    assert (
        await send_password_reset_email("ali@example.com", "ali", "998877", 15) is True
    )

    assert len(sent) == 4
    assert sent[0]["To"] == "ali@example.com"
    assert "112233" in sent[0].get_body(preferencelist=("plain",)).get_content()
    assert sent[1]["To"] == "newali@example.com"
    assert "445566" in sent[1].get_body(preferencelist=("plain",)).get_content()
    assert sent[2]["To"] == "ali@example.com"
    body2 = sent[2].get_body(preferencelist=("plain",)).get_content()
    assert "778899" in body2
    assert "09123456789" in body2
    assert sent[3]["To"] == "ali@example.com"
    assert "998877" in sent[3].get_body(preferencelist=("plain",)).get_content()
