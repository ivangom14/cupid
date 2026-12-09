"""Email adapters: SMTP (Mailpit in development), in-memory (tests), console (development)."""

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from cupid_api.modules.identity.application.ports import OutboundEmail

logger = logging.getLogger("cupid_api.identity")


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
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._username = username
        self._password = password
        self._starttls = starttls

    async def send(self, message: OutboundEmail) -> None:
        try:
            await asyncio.to_thread(self._send_blocking, message)
        except Exception as exc:
            # Failure class only. Never `logger.exception`: smtplib errors embed the recipient
            # address and server replies (SMTPRecipientsRefused({'a@b.c': ...})).
            logger.error("email delivery failed", extra={"error_class": type(exc).__name__})

    def _send_blocking(self, message: OutboundEmail) -> None:
        mime = EmailMessage()
        mime["From"] = self._sender
        mime["To"] = message.to
        mime["Subject"] = message.subject
        mime.set_content(message.body)
        with smtplib.SMTP(self._host, self._port, timeout=10) as smtp:
            if self._starttls:
                smtp.starttls(context=ssl.create_default_context())
            if self._username and self._password:
                smtp.login(self._username, self._password)
            smtp.send_message(mime)
