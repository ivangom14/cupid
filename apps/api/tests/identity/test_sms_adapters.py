"""Phase 14B (ADR 0033): SMS adapters and their configuration guards. No real provider is called:
the Twilio adapter only talks to an `httpx.MockTransport`."""

import logging
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.ports import OutboundSms, SmsDeliveryError
from cupid_api.modules.identity.bootstrap import build_sms_sender
from cupid_api.modules.identity.infrastructure.sms_senders import (
    FileSmsSender,
    MemorySmsSender,
    TwilioSmsSender,
)
from cupid_api.modules.identity.infrastructure.sms_templates import phone_code

from .conftest import make_settings

TO = "+34612345678"
TWILIO: dict[str, Any] = {
    "sms_provider": "twilio",
    "twilio_account_sid": "AC00000000000000000000000000000000",
    "twilio_auth_token": SecretStr("not-a-real-token"),
    "twilio_messaging_service_sid": "MG00000000000000000000000000000000",
}


def _twilio(handler: Any, **kwargs: Any) -> TwilioSmsSender:
    values: dict[str, Any] = {
        "account_sid": "AC123",
        "auth_token": "secret",
        "from_number": None,
        "messaging_service_sid": "MG123",
        "timeout": 5.0,
        "transport": httpx.MockTransport(handler),
    }
    values.update(kwargs)
    return TwilioSmsSender(**values)


# ------------------------------------------------------------------ template
def test_template_is_short_and_has_the_code_once() -> None:
    message = phone_code(TO, "482913", 10, "cupii")
    assert message.body.count("482913") == 1
    assert "cupii" in message.body
    assert "http" not in message.body
    assert len(message.body) <= 140


# ------------------------------------------------------------------ adapters
async def test_memory_sender_keeps_messages_in_process() -> None:
    sender = MemorySmsSender()
    await sender.send(OutboundSms(TO, "hola"))
    assert sender.outbox[0].to == TO


async def test_file_sender_writes_a_private_outbox_file(tmp_path: Path) -> None:
    sender = FileSmsSender(tmp_path / "sms")
    await sender.send(OutboundSms(TO, "Tu código es 111222"))
    files = list((tmp_path / "sms").iterdir())
    assert len(files) == 1
    assert "111222" in files[0].read_text()
    assert files[0].stat().st_mode & 0o077 == 0


async def test_twilio_sender_posts_the_message_form() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={"sid": "SM1"})

    await _twilio(handler).send(OutboundSms(TO, "Tu código es 123456"))
    request = seen[0]
    assert request.url.path == "/2010-04-01/Accounts/AC123/Messages.json"
    form = parse_qs(request.content.decode())
    assert form == {"To": [TO], "Body": ["Tu código es 123456"], "MessagingServiceSid": ["MG123"]}
    assert request.headers["authorization"].startswith("Basic ")


async def test_twilio_sender_uses_the_from_number_without_a_service() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={})

    sender = _twilio(handler, from_number="+34600000000", messaging_service_sid=None)
    await sender.send(OutboundSms(TO, "x"))
    assert parse_qs(seen[0].content.decode())["From"] == ["+34600000000"]


@pytest.mark.parametrize("status", [400, 401, 429, 500])
async def test_twilio_errors_raise_without_leaking(
    status: int, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"message": f"bad number {TO}"})

    with pytest.raises(SmsDeliveryError) as exc:
        await _twilio(handler).send(OutboundSms(TO, "Tu código es 123456"))
    logs = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    for secret in (TO, "123456", "secret"):
        assert secret not in logs
        assert secret not in str(exc.value)


async def test_twilio_error_code_is_logged_without_the_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"code": 21608, "message": f"The number {TO} is unverified."}
        )

    with pytest.raises(SmsDeliveryError):
        await _twilio(handler).send(OutboundSms(TO, "Tu código es 123456"))
    refused = [r for r in caplog.records if r.getMessage() == "sms refused by the provider"]
    assert refused[0].__dict__["provider_code"] == 21608
    logs = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert TO not in logs
    assert "AC123" not in logs  # httpx request lines (with the Account SID) stay quiet


async def test_twilio_transport_failure_raises_delivery_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(SmsDeliveryError):
        await _twilio(handler).send(OutboundSms(TO, "x"))


# ------------------------------------------------------------------ configuration guards
def test_default_provider_is_disabled() -> None:
    settings = Settings(app_env="test")
    assert settings.sms_provider == "disabled"
    assert settings.phone_auth_enabled is False
    assert build_sms_sender(settings) is None


def test_memory_only_in_test_and_file_only_in_development() -> None:
    with pytest.raises(ValidationError, match="memory"):
        make_settings(
            app_env="development",
            sms_provider="memory",
            auth_token_secret=SecretStr("d" * 48),
        )
    with pytest.raises(ValidationError, match="file"):
        make_settings(app_env="test", sms_provider="file")
    assert isinstance(build_sms_sender(make_settings()), MemorySmsSender)


def test_twilio_requires_complete_credentials() -> None:
    with pytest.raises(ValidationError, match="TWILIO_ACCOUNT_SID"):
        make_settings(sms_provider="twilio")
    with pytest.raises(ValidationError, match="exactly one"):
        make_settings(**{**TWILIO, "twilio_from_number": "+34600000000"})
    with pytest.raises(ValidationError, match="exactly one"):
        make_settings(**{**TWILIO, "twilio_messaging_service_sid": None})
    sender = build_sms_sender(make_settings(**TWILIO))
    assert isinstance(sender, TwilioSmsSender)


def test_twilio_token_never_in_repr() -> None:
    settings = make_settings(**TWILIO)
    assert "not-a-real-token" not in repr(settings)


def test_region_list_is_validated_and_normalized() -> None:
    assert make_settings(sms_allowed_regions=[" es ", "fr"]).sms_allowed_regions == ["ES", "FR"]
    with pytest.raises(ValidationError, match="SMS_ALLOWED_REGIONS"):
        make_settings(sms_allowed_regions=[])
    with pytest.raises(ValidationError, match="SMS_ALLOWED_REGIONS"):
        make_settings(sms_allowed_regions=["ESP"])
