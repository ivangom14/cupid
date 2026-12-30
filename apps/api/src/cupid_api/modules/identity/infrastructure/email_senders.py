"""Email adapters: SMTP (Mailpit in development, any transactional provider's SMTP relay when
deployed), in-memory (tests), console (development), plus the suppression wrapper (Phase 14).

Logging rule (E-04): only the template `kind`, the outcome, the attempt count and the error CLASS.
Never the recipient, the subject line with personal data, the body (codes) or server replies.
"""

import asyncio
import logging
import smtplib
import ssl
import uuid
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from cupid_api.modules.identity.application.ports import EmailSender, OutboundEmail
from cupid_api.modules.identity.domain.test_accounts import is_test_account_email

logger = logging.getLogger("cupid_api.identity")

# Transient: worth another attempt (connection problems, 4xx temporary replies).
_TRANSIENT = (
    smtplib.SMTPConnectError,
    smtplib.SMTPServerDisconnected,
    smtplib.SMTPHeloError,
    TimeoutError,
    ConnectionError,
    OSError,
)


class MemoryEmailSender:
    """Keeps messages in memory. Tests only (never staging/production)."""

    def __init__(self) -> None:
        self.outbox: list[OutboundEmail] = []

    async def send(self, message: OutboundEmail) -> None:
        self.outbox.append(message)


class ConsoleEmailSender:
    """Prints the message (including its code) to stdout. Development only."""

    async def send(self, message: OutboundEmail) -> None:
        print(
            f"--- email (console backend) ---\nTo: {message.to}\n"
            f"Subject: {message.subject}\n\n{message.body}\n---"
        )


class SuppressingEmailSender:
    """Drops every message addressed to a controlled test address (`*full@example.com`).

    Second line of defence: `IdentityService.drain_outbox` already filters them. `example.com`
    (RFC 2606) never receives mail, so suppressing can never hide a real person's message.
    """

    def __init__(self, inner: EmailSender) -> None:
        self.inner = inner

    async def send(self, message: OutboundEmail) -> None:
        if is_test_account_email(message.to.strip().lower()):
            logger.info("email suppressed", extra={"kind": message.kind, "reason": "test_account"})
            return
        await self.inner.send(message)


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, smtplib.SMTPResponseException):
        return 400 <= exc.smtp_code < 500
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return all(400 <= code < 500 for code, _ in exc.recipients.values())
    return isinstance(exc, _TRANSIENT)


class SmtpEmailSender:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        sender: str,
        username: str | None = None,
        password: str | None = None,
        starttls: bool = False,
        use_ssl: bool = False,
        timeout: float = 10.0,
        reply_to: str | None = None,
        max_attempts: int = 3,
        retry_base_seconds: float = 1.0,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._username = username
        self._password = password
        self._starttls = starttls
        self._ssl = use_ssl
        self._timeout = timeout
        self._reply_to = reply_to
        self._max_attempts = max(1, max_attempts)
        self._retry_base = max(0.0, retry_base_seconds)

    async def send(self, message: OutboundEmail) -> None:
        # One Message-ID for every attempt: a relay that accepted an attempt whose reply was lost
        # sees the same id again (providers and clients deduplicate on it; no double codes).
        mime = self._build(message)
        attempt = 0
        while True:
            attempt += 1
            try:
                await asyncio.to_thread(self._send_blocking, mime)
            except Exception as exc:
                # Never `logger.exception`: smtplib errors embed the recipient address and the
                # server replies (SMTPRecipientsRefused({'a@b.c': ...})).
                if attempt < self._max_attempts and _is_transient(exc):
                    await asyncio.sleep(self._retry_base * (2 ** (attempt - 1)))
                    continue
                logger.error(
                    "email delivery failed",
                    extra={
                        "kind": message.kind,
                        "attempts": attempt,
                        "error_class": type(exc).__name__,
                        "transient": _is_transient(exc),
                    },
                )
                return
            logger.info("email sent", extra={"kind": message.kind, "attempts": attempt})
            return

    def _build(self, message: OutboundEmail) -> EmailMessage:
        mime = EmailMessage()
        mime["From"] = self._sender
        mime["To"] = message.to
        mime["Subject"] = message.subject
        mime["Date"] = formatdate(localtime=False)
        domain = self._sender.rsplit("@", 1)[-1].strip(" >") or "cupii.local"
        mime["Message-ID"] = make_msgid(idstring=uuid.uuid4().hex[:12], domain=domain)
        if self._reply_to:
            mime["Reply-To"] = self._reply_to
        # Transactional, not bulk: no tracking pixels, no list headers, auto-replies suppressed.
        mime["Auto-Submitted"] = "auto-generated"
        mime["X-Auto-Response-Suppress"] = "All"
        mime.set_content(message.body)
        if message.html:
            mime.add_alternative(message.html, subtype="html")
        return mime

    def _send_blocking(self, mime: EmailMessage) -> None:
        context = ssl.create_default_context()
        smtp: smtplib.SMTP
        if self._ssl:
            smtp = smtplib.SMTP_SSL(self._host, self._port, timeout=self._timeout, context=context)
        else:
            smtp = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
        with smtp:
            if self._starttls and not self._ssl:
                smtp.starttls(context=context)
            if self._username and self._password:
                smtp.login(self._username, self._password)
            smtp.send_message(mime)
