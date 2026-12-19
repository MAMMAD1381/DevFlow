import json

import httpx
import pytest

from app.config import settings
from app.service import sms
from app.service.sms import (
    MailpitSmsProvider,
    MelipayamakSmsProvider,
    SmsDeliveryError,
    get_sms_provider,
    send_phone_verification_otp,
)


def test_get_sms_provider_switches_by_setting(monkeypatch):
    monkeypatch.setattr(settings, "sms_provider", "mailpit")
    assert isinstance(get_sms_provider(), MailpitSmsProvider)

    monkeypatch.setattr(settings, "sms_provider", "melipayamak")
    assert isinstance(get_sms_provider(), MelipayamakSmsProvider)


async def test_mailpit_sms_provider_routes_otp_to_email_and_logs(monkeypatch, caplog):
    sent: list[tuple[str, str, str, str, int]] = []

    async def _fake_send_email(
        email: str, username: str, phone: str, code: str, expire_minutes: int
    ) -> bool:
        sent.append((email, username, phone, code, expire_minutes))
        return True

    monkeypatch.setattr(settings, "sms_provider", "mailpit")
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(sms, "send_phone_verification_email", _fake_send_email)

    with caplog.at_level("INFO"):
        ok = await send_phone_verification_otp(
            phone="09123456789",
            code="123456",
            expire_minutes=15,
            email="ali@example.com",
            username="ali",
        )

    assert ok is True
    assert sent == [("ali@example.com", "ali", "09123456789", "123456", 15)]
    assert "dev sms verification routed to mailpit" in caplog.text


async def test_mailpit_sms_provider_requires_email():
    provider = MailpitSmsProvider()
    with pytest.raises(SmsDeliveryError) as exc_info:
        await provider.send_otp(
            phone="09123456789", code="123456", expire_minutes=15, email=None
        )
    assert exc_info.value.permanent is True


async def test_melipayamak_requires_credentials_and_body_id(monkeypatch):
    monkeypatch.setattr(settings, "melipayamak_username", None)
    monkeypatch.setattr(settings, "melipayamak_password", None)
    monkeypatch.setattr(settings, "melipayamak_body_id", None)

    provider = MelipayamakSmsProvider()
    with pytest.raises(SmsDeliveryError) as exc_info:
        await provider.send_otp(phone="09123456789", code="123456", expire_minutes=15)
    assert exc_info.value.permanent is True


async def test_melipayamak_sends_pattern_payload_and_handles_success(monkeypatch):
    captured: list[tuple[str, dict]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured.append((str(request.url), json.loads(request.content.decode("utf-8"))))
        return httpx.Response(
            200, json={"Value": "12345", "RetStatus": 1, "StrRetStatus": "Ok"}
        )

    real_async_client = httpx.AsyncClient

    def _mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(_handler)
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(settings, "sms_provider", "melipayamak")
    monkeypatch.setattr(settings, "melipayamak_username", "api_user")
    monkeypatch.setattr(settings, "melipayamak_password", "api_pass")
    monkeypatch.setattr(settings, "melipayamak_body_id", 4242)
    monkeypatch.setattr(
        settings,
        "melipayamak_api_url",
        "https://rest.payamak-panel.com/api/SendSMS/BaseServiceNumber",
    )
    monkeypatch.setattr(sms.httpx, "AsyncClient", _mock_client)

    ok = await send_phone_verification_otp(
        phone="09123456789", code="654321", expire_minutes=15
    )

    assert ok is True
    assert captured == [
        (
            "https://rest.payamak-panel.com/api/SendSMS/BaseServiceNumber",
            {
                "username": "api_user",
                "password": "api_pass",
                "text": "654321",
                "to": "09123456789",
                "bodyId": 4242,
            },
        )
    ]


@pytest.mark.parametrize(
    ("status_code", "body", "exc_to_raise", "expected_permanent"),
    [
        (502, {"error": "bad gateway"}, None, False),
        (401, {"error": "unauthorized"}, None, True),
        (200, {"RetStatus": 0, "StrRetStatus": "Invalid pattern"}, None, True),
        (200, None, None, False),
        (None, None, httpx.ConnectError("network down"), False),
    ],
)
async def test_melipayamak_error_classification(
    monkeypatch, status_code, body, exc_to_raise, expected_permanent
):
    def _handler(request: httpx.Request) -> httpx.Response:
        if exc_to_raise is not None:
            raise exc_to_raise
        if body is None:
            return httpx.Response(status_code or 200, content=b"not-json")
        return httpx.Response(status_code or 200, json=body)

    real_async_client = httpx.AsyncClient

    def _mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(_handler)
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(settings, "melipayamak_username", "api_user")
    monkeypatch.setattr(settings, "melipayamak_password", "api_pass")
    monkeypatch.setattr(settings, "melipayamak_body_id", 4242)
    monkeypatch.setattr(sms.httpx, "AsyncClient", _mock_client)

    provider = MelipayamakSmsProvider()
    with pytest.raises(SmsDeliveryError) as exc_info:
        await provider.send_otp(phone="09123456789", code="123456", expire_minutes=15)

    assert exc_info.value.permanent is expected_permanent
