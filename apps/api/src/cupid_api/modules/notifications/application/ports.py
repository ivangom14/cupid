"""Port of the external push provider (ADR 0027 §6). Business logic never sees a provider.

Results distinguish what the provider ACCEPTED from what reached a device: Expo's `ok` ticket means
Expo took the message (`sent`); only a later `ok` receipt means APNs/FCM accepted it (`accepted`).
Neither proves the person saw it.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol


class SendStatus(StrEnum):
    TICKET = "ticket"  # provider took it; a receipt will follow (`ticket_id`)
    TEMPORARY = "temporary"  # retry later (429, 5xx, timeout, network)
    PERMANENT = "permanent"  # never retry this message (400, too big, bad credentials)
    INVALID_TOKEN = "invalid_token"  # noqa: S105 - the device is no longer registered: deactivate it


@dataclass(frozen=True, slots=True)
class PushMessage:
    token: str
    title: str
    body: str
    # Navigation only: {v, nid?, kind, target, ref}; never personal data.
    data: dict[str, Any]
    ttl_seconds: int
    priority: str  # "high" | "normal"
    channel_id: str  # Android channel (= category)
    thread_id: str | None = None  # iOS grouping (conversation, kind)


@dataclass(frozen=True, slots=True)
class SendResult:
    status: SendStatus
    ticket_id: str | None = None
    error_code: str | None = None  # provider code (e.g. DeviceNotRegistered) or http_<n>/timeout


@dataclass(frozen=True, slots=True)
class ReceiptResult:
    ticket_id: str
    status: SendStatus  # TICKET is never returned here: ok = accepted (see `accepted`)
    accepted: bool = False
    error_code: str | None = None


@dataclass
class ReceiptBatch:
    results: dict[str, ReceiptResult] = field(default_factory=dict)  # missing = not ready yet


class PushProvider(Protocol):
    name: str

    async def send(self, messages: list[PushMessage]) -> list[SendResult]:
        """One result per message, same order. Never raises for provider/network failures: they
        come back as TEMPORARY results (a bug in the caller may still raise)."""

    async def receipts(self, ticket_ids: list[str]) -> ReceiptBatch:
        """Receipts that are ready. Never raises for provider/network failures (empty batch)."""
