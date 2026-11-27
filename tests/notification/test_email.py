import smtplib
from datetime import UTC, datetime

import pytest

from app.config import settings
from app.service import notification
from app.service.email_templates import render_login_email, render_welcome_email
from app.service.notification import (
    EmailDeliveryError,
    send_login_email,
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


async def test_send_email_skips_in_development_without_smtp_host(
    monkeypatch, caplog
):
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