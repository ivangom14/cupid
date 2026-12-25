"""In-memory provider for tests (`push_provider=fake`): nothing leaves the process."""

import itertools
from dataclasses import dataclass, field

from cupid_api.modules.notifications.application.ports import (
    PushMessage,
    ReceiptBatch,
    ReceiptResult,
    SendResult,
    SendStatus,
)

OK = "ok"
TEMPORARY = "temporary"
PERMANENT = "permanent"
INVALID = "invalid_token"
EXPLODE = "explode"


@dataclass
class FakePushProvider:
    """Programmable per token: `outcomes[token]` (default ok). `receipt_outcomes[ticket]`:
    ok | permanent | invalid_token | None (not ready)."""

    name: str = "fake"
    outcomes: dict[str, str] = field(default_factory=dict)
    receipt_outcomes: dict[str, str | None] = field(default_factory=dict)
    default_receipt: str | None = OK
    sent: list[PushMessage] = field(default_factory=list)
    receipt_queries: list[list[str]] = field(default_factory=list)
    _tickets: "itertools.count[int]" = field(default_factory=itertools.count)

    async def send(self, messages: list[PushMessage]) -> list[SendResult]:
        results: list[SendResult] = []
        for message in messages:
            outcome = self.outcomes.get(message.token, OK)
            if outcome == EXPLODE:
                raise RuntimeError("fake provider failure")
            if outcome == OK:
                self.sent.append(message)
                results.append(
                    SendResult(SendStatus.TICKET, ticket_id=f"ticket-{next(self._tickets)}")
                )
            elif outcome == TEMPORARY:
                results.append(SendResult(SendStatus.TEMPORARY, error_code="http_503"))
            elif outcome == INVALID:
                results.append(
                    SendResult(SendStatus.INVALID_TOKEN, error_code="DeviceNotRegistered")
                )
            else:
                results.append(SendResult(SendStatus.PERMANENT, error_code="MessageTooBig"))
        return results

    async def receipts(self, ticket_ids: list[str]) -> ReceiptBatch:
        self.receipt_queries.append(list(ticket_ids))
        batch = ReceiptBatch()
        for ticket in ticket_ids:
            outcome = self.receipt_outcomes.get(ticket, self.default_receipt)
            if outcome is None:
                continue
            status = {
                OK: SendStatus.TICKET,
                INVALID: SendStatus.INVALID_TOKEN,
            }.get(outcome, SendStatus.PERMANENT)
            batch.results[ticket] = ReceiptResult(
                ticket,
                status,
                accepted=outcome == OK,
                error_code=None if outcome == OK else outcome,
            )
        return batch
