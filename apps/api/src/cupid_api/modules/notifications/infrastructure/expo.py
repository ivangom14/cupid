"""Expo Push Service adapter (ADR 0027 §10). Never logs tokens, texts or response bodies.

`ok` ticket = Expo took the message; `ok` receipt = APNs/FCM accepted it. Neither means the
person saw it.
"""

import logging
from typing import Any

import httpx

from cupid_api.modules.notifications.application.ports import (
    PushMessage,
    ReceiptBatch,
    ReceiptResult,
    SendResult,
    SendStatus,
)

logger = logging.getLogger("cupid_api.notifications")

SEND_URL = "https://exp.host/--/api/v2/push/send"
RECEIPTS_URL = "https://exp.host/--/api/v2/push/getReceipts"
SEND_CHUNK = 100
RECEIPT_CHUNK = 1000
_MIXED_PROJECTS = "PUSH_TOO_MANY_EXPERIENCE_IDS"


def _status_of(error: str | None) -> SendStatus:
    if error == "DeviceNotRegistered":
        return SendStatus.INVALID_TOKEN
    if error == "MessageRateExceeded":
        return SendStatus.TEMPORARY
    return SendStatus.PERMANENT


def _payload(message: PushMessage) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "to": message.token,
        "title": message.title,
        "body": message.body,
        "data": message.data,
        "ttl": message.ttl_seconds,
        "priority": message.priority,
        "channelId": message.channel_id,
    }
    if message.thread_id:
        payload["threadId"] = message.thread_id
    return payload


def _error_of(entry: dict[str, Any]) -> str | None:
    details = entry.get("details")
    error = details.get("error") if isinstance(details, dict) else None
    return str(error)[:64] if error else None


class ExpoPushProvider:
    name = "expo"

    def __init__(
        self,
        access_token: str | None,
        timeout_seconds: float,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._headers = {"Accept": "application/json"}
        if access_token:
            self._headers["Authorization"] = f"Bearer {access_token}"
        self._timeout = timeout_seconds
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=self._timeout, headers=self._headers, transport=self._transport
        )

    async def send(self, messages: list[PushMessage]) -> list[SendResult]:
        results: list[SendResult] = []
        async with self._client() as client:
            for start in range(0, len(messages), SEND_CHUNK):
                results.extend(await self._send(client, messages[start : start + SEND_CHUNK]))
        return results

    async def _send(self, client: httpx.AsyncClient, chunk: list[PushMessage]) -> list[SendResult]:
        def all_as(status: SendStatus, code: str) -> list[SendResult]:
            return [SendResult(status, error_code=code) for _ in chunk]

        try:
            response = await client.post(SEND_URL, json=[_payload(m) for m in chunk])
        except httpx.TimeoutException:
            return all_as(SendStatus.TEMPORARY, "timeout")
        except httpx.HTTPError:
            return all_as(SendStatus.TEMPORARY, "network")
        code = response.status_code
        if code == 429 or code >= 500:
            return all_as(SendStatus.TEMPORARY, f"http_{code}")
        if code >= 300:
            # One token of another Expo project would fail the whole batch: send them one by one.
            if len(chunk) > 1 and _MIXED_PROJECTS in response.text:
                out: list[SendResult] = []
                for message in chunk:
                    out.extend(await self._send(client, [message]))
                return out
            logger.warning("push send rejected", extra={"status": code})
            return all_as(SendStatus.PERMANENT, f"http_{code}")
        try:
            tickets = response.json()["data"]
            if isinstance(tickets, dict) and len(chunk) == 1:
                tickets = [tickets]
            if not isinstance(tickets, list) or len(tickets) != len(chunk):
                return all_as(SendStatus.TEMPORARY, "bad_response")
            results: list[SendResult] = []
            for ticket in tickets:
                if ticket["status"] == "ok":
                    results.append(SendResult(SendStatus.TICKET, ticket_id=str(ticket["id"])))
                else:
                    error = _error_of(ticket)
                    results.append(SendResult(_status_of(error), error_code=error or "error"))
            return results
        except (ValueError, KeyError, TypeError, AttributeError):
            return all_as(SendStatus.TEMPORARY, "bad_response")

    async def receipts(self, ticket_ids: list[str]) -> ReceiptBatch:
        batch = ReceiptBatch()
        async with self._client() as client:
            for start in range(0, len(ticket_ids), RECEIPT_CHUNK):
                ids = ticket_ids[start : start + RECEIPT_CHUNK]
                try:
                    response = await client.post(RECEIPTS_URL, json={"ids": ids})
                    if response.status_code != 200:
                        continue
                    data = response.json()["data"]
                    for ticket_id, entry in data.items():
                        ok = entry["status"] == "ok"
                        error = None if ok else _error_of(entry) or "error"
                        status = SendStatus.TICKET
                        if not ok:
                            # A rate-limited message is not resent from a receipt: failed.
                            status = _status_of(error)
                            if status == SendStatus.TEMPORARY:
                                status = SendStatus.PERMANENT
                        batch.results[ticket_id] = ReceiptResult(
                            ticket_id, status, accepted=ok, error_code=error
                        )
                except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                    continue
        return batch
