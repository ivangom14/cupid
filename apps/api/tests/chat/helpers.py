"""Helpers of the chat tests: real matches (through the real decision flow), direct matches for
bulk scenarios, and drivers of the application services (which carry no HTTP rate limits)."""

import uuid
from typing import Any

from cupid_api.modules.chat.application import messages, reading
from cupid_api.modules.chat.application.context import ChatContext
from tests.connections.factory import Opp, api_pair
from tests.matchmaking.helpers import ApiUser, Bed

JSON_FORBIDDEN = {
    "accountId",
    "senderId",
    "fromId",
    "authorId",
    "cupidId",
    "accountLow",
    "accountHigh",
}


def chat_ctx(bed: Bed) -> ChatContext:
    ctx: ChatContext = bed.h.app.state.chat
    return ctx


def op() -> dict[str, str]:
    return {"operationId": str(uuid.uuid4())}


def decision(kind: str = "interested") -> dict[str, str]:
    return {"decision": kind, "operationId": str(uuid.uuid4())}


async def connected(bed: Bed) -> tuple[ApiUser, ApiUser, str]:
    """Ana and Ben with a REAL mutual match (two «Me interesa»); returns the match/chat id."""
    ana, ben, opp = await api_pair(bed)
    await ana.post(f"/recommendations/{opp.rec[ana.id]}/decision", decision())
    r = await ben.post(f"/recommendations/{opp.rec[ben.id]}/decision", decision())
    assert r.status_code == 201 and r.json()["matchId"], r.text
    return ana, ben, str(r.json()["matchId"])


async def connected_with_opp(bed: Bed) -> tuple[ApiUser, ApiUser, Opp, str]:
    ana, ben, opp = await api_pair(bed)
    await ana.post(f"/recommendations/{opp.rec[ana.id]}/decision", decision())
    r = await ben.post(f"/recommendations/{opp.rec[ben.id]}/decision", decision())
    assert r.status_code == 201 and r.json()["matchId"], r.text
    return ana, ben, opp, str(r.json()["matchId"])


async def add_match(bed: Bed, a: uuid.UUID, b: uuid.UUID) -> uuid.UUID:
    """A match row between two existing accounts, inserted by SQL: a TEST FIXTURE for scenarios
    that need many conversations (production creates matches only in `decisions`)."""
    low, high = sorted((a, b))
    match_id = uuid.uuid4()
    await bed.sql(
        "INSERT INTO matches (id, account_low, account_high, status, rules_version, created_at)"
        " VALUES (:i, :l, :h, 'active', 'test', :t)",
        i=match_id,
        l=low,
        h=high,
        t=bed.now,
    )
    return match_id


async def send(user: ApiUser, conv: str, body: str = "hola", cid: uuid.UUID | None = None) -> Any:
    return await user.post(
        f"/conversations/{conv}/messages",
        {"clientMessageId": str(cid or uuid.uuid4()), "body": body},
    )


async def send_direct(
    bed: Bed,
    who: uuid.UUID,
    conv: str | uuid.UUID,
    body: str = "hola",
    cid: uuid.UUID | None = None,
) -> Any:
    """Through the application service (no HTTP limits): bulk and concurrency scenarios."""
    async with bed.sm() as s:
        return await messages.send_message(
            s,
            chat_ctx(bed),
            who,
            uuid.UUID(str(conv)),
            cid or uuid.uuid4(),
            body,
            bed.now,
        )


async def read_direct(bed: Bed, who: uuid.UUID, conv: str | uuid.UUID, up_to: int) -> Any:
    async with bed.sm() as s:
        return await reading.mark_read(s, chat_ctx(bed), who, uuid.UUID(str(conv)), up_to, bed.now)


async def conversation_row(bed: Bed, conv: str) -> Any:
    rows = await bed.sql(
        "SELECT * FROM chat_conversations WHERE match_id = :i", i=uuid.UUID(str(conv))
    )
    return rows[0] if rows else None


async def message_count(bed: Bed, conv: str | None = None) -> int:
    if conv is None:
        return int(await bed.scalar("SELECT count(*) FROM chat_messages"))
    return int(
        await bed.scalar(
            "SELECT count(*) FROM chat_messages WHERE conversation_id = :c", c=uuid.UUID(str(conv))
        )
    )
