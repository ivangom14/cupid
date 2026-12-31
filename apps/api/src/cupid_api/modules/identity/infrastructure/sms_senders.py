"""SMS adapters behind the `SmsSender` port (Phase 14B, ADR 0033).

- `MemorySmsSender`: tests only (the settings refuse it elsewhere). Nothing leaves the process.
- `FileSmsSender`: development only. Writes one text file per SMS in a local outbox directory
  (like a mailbox for Mailpit): codes never go to the logs.
- `TwilioSmsSender`: real SMS through Twilio's Messages API. Paid: only with explicit
  authorisation and the TWILIO_* settings. Not exercised against the real service in this repo.

Logs carry only the kind, the outcome and the error class: never the number, body or code.
"""

import asyncio
import logging
import secrets
from pathlib import Path

import httpx

from cupid_api.modules.identity.application.ports import OutboundSms, SmsDeliveryError

logger = logging.getLogger("cupid_api.identity.sms")


# httpx logs every request URL at INFO (here it carries the Twilio Account SID): keep it quiet.
logging.getLogger("httpx").setLevel(logging.WARNING)


def _error_code(response: httpx.Response) -> int | None:
    try:
        code = response.json().get("code")
    except (ValueError, AttributeError):
        return None
    return code if isinstance(code, int) and not isinstance(code, bool) else None


class MemorySmsSender:
    def __init__(self) -> None:
        self.outbox: list[OutboundSms] = []

    async def send(self, message: OutboundSms) -> None:
        self.outbox.append(message)


class FileSmsSender:
    def __init__(self, directory: Path) -> None:
        self._dir = directory

    async def send(self, message: OutboundSms) -> None:
        def write() -> None:
            self._dir.mkdir(parents=True, exist_ok=True)
            name = f"{secrets.token_hex(6)}.txt"
            path = self._dir / name
            path.write_text(f"To: {message.to}\n\n{message.body}\n", encoding="utf-8")
            path.chmod(0o600)

        await asyncio.to_thread(write)
        logger.info("sms written to the development outbox", extra={"kind": message.kind})


class TwilioSmsSender:
    """`POST /2010-04-01/Accounts/{sid}/Messages.json` (form-encoded, HTTP basic auth)."""

    BASE_URL = "https://api.twilio.com"

    def __init__(
        self,
        *,
        account_sid: str,
        auth_token: str,
        from_number: str | None,
        messaging_service_sid: str | None,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._sid = account_sid
        self._auth = (account_sid, auth_token)
        self._from = from_number
        self._service = messaging_service_sid
        self._timeout = timeout
        self._transport = transport

    async def send(self, message: OutboundSms) -> None:
        data = {"To": message.to, "Body": message.body}
        if self._service:
            data["MessagingServiceSid"] = self._service
        elif self._from:
            data["From"] = self._from
        url = f"{self.BASE_URL}/2010-04-01/Accounts/{self._sid}/Messages.json"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(url, data=data, auth=self._auth)
        except httpx.HTTPError as exc:
            logger.warning(
                "sms delivery failed", extra={"kind": message.kind, "error": type(exc).__name__}
            )
            raise SmsDeliveryError("transport") from None
        if response.status_code >= 400:
            # Only Twilio's numeric error code (e.g. 21608 = unverified number on a trial
            # account): never its message, which can quote the destination number.
            logger.warning(
                "sms refused by the provider",
                extra={
                    "kind": message.kind,
                    "status": response.status_code,
                    "provider_code": _error_code(response),
                },
            )
            raise SmsDeliveryError(f"status {response.status_code}")
        logger.info("sms accepted by the provider", extra={"kind": message.kind})
