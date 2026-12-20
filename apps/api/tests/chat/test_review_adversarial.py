"""Independent review (subagent D, Phase 9): adversarial tests. The defects they demonstrated
(D-02, D-03) were fixed by the orchestrator; every test must pass."""

import asyncio
import uuid

import pytest

from tests.chat.helpers import connected, message_count, send, send_direct
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def test_a_lone_surrogate_in_the_body_never_causes_a_500(bed: Bed) -> None:
    """JSON `\\ud800` is a lone surrogate: PostgreSQL/psycopg cannot store it."""
    ana, _ben, conv = await connected(bed)
    cid = uuid.uuid4()
    raw = f'{{"clientMessageId": "{cid}", "body": "hola \\ud800 mundo"}}'.encode()
    r = await bed.h.client.post(
        f"/api/v1/conversations/{conv}/messages",
        content=raw,
        headers={**ana.headers(), "Content-Type": "application/json"},
    )
    assert r.status_code in (201, 422), (r.status_code, r.text[:200])
    assert await message_count(bed) == (1 if r.status_code == 201 else 0)


@pytest.mark.parametrize("body", ["\u2800", "\u3164", "\u115f\u1160", "\u034f", "\uffa0"])
async def test_bodies_with_only_invisible_characters_are_refused(bed: Bed, body: str) -> None:
    ana, _ben, conv = await connected(bed)
    r = await send(ana, conv, body)
    assert r.status_code == 422 and r.json()["code"] == "message_empty", r.text


async def test_nfc_expansion_is_checked_after_normalising_and_never_breaks_the_database(
    bed: Bed,
) -> None:
    ana, _ben, conv = await connected(bed)
    # U+0344 expands to two code points under NFC: 1500 raw => 3000 stored => too long (422).
    r = await send(ana, conv, "\u0344" * 1500)
    assert r.status_code == 422 and r.json()["code"] == "message_too_long", r.text
    # 2000 astral characters are exactly at the limit in code points (PostgreSQL char_length).
    ok = await send(ana, conv, "😀" * 2000)
    assert ok.status_code == 201, ok.text[:200]
    assert (await send(ana, conv, "😀" * 2001)).status_code == 422


async def test_validation_errors_never_echo_the_message_text(bed: Bed) -> None:
    ana, _ben, conv = await connected(bed)
    marker = "MARCADOR-SECRETO-ñ"
    r = await ana.post(
        f"/conversations/{conv}/messages", {"clientMessageId": "no-uuid", "body": marker}
    )
    assert r.status_code == 422 and marker not in r.text
    r = await ana.post(
        f"/conversations/{conv}/messages",
        {"clientMessageId": str(uuid.uuid4()), "body": marker * 2000},
    )
    assert r.status_code == 422 and marker not in r.text


async def test_same_client_message_id_in_two_conversations_of_the_same_sender(bed: Bed) -> None:
    from tests.chat.helpers import add_match
    from tests.connections.factory import make_api_person

    ana, _ben, conv1 = await connected(bed)
    zoe = await make_api_person(
        bed, "zoe@example.com", "Zoe", gender="woman", genders=("man",), cupid=True, seeking=False
    )
    conv2 = str(await add_match(bed, ana.id, zoe.id))
    cid = uuid.uuid4()
    one, two = await send(ana, conv1, "uno", cid), await send(ana, conv2, "dos", cid)
    assert (one.status_code, two.status_code) == (201, 201)
    assert one.json()["message"]["id"] != two.json()["message"]["id"]


async def test_block_racing_with_sends_leaves_consistent_counters_and_a_closed_chat(
    bed: Bed,
) -> None:
    ana, ben, conv = await connected(bed)

    async def block() -> int:
        await asyncio.sleep(0.02)
        r = await ana.post(
            "/safety/blocks",
            {"target": {"kind": "conversation", "id": conv}, "operationId": str(uuid.uuid4())},
        )
        return int(r.status_code)

    async def spam(i: int) -> str:
        try:
            await send_direct(bed, ben.id, conv, f"m{i}")
        except Exception as exc:  # 410 once the match ended
            return type(exc).__name__
        return "ok"

    results = await asyncio.gather(block(), *[spam(i) for i in range(40)])
    assert results[0] == 201
    delivered = sum(1 for r in results[1:] if r == "ok")
    assert await message_count(bed, conv) == delivered
    assert all(r in ("ok", "ChatError") for r in results[1:]), results
    # After the block committed, nothing can be written or read, by anyone.
    assert (await send(ben, conv, "tarde")).status_code == 410
    assert (await send(ana, conv, "tarde")).status_code == 410
    assert await message_count(bed, conv) == delivered
    row = (await bed.sql("SELECT * FROM chat_conversations"))[0]
    assert row.last_seq == delivered and row.low_unread + row.high_unread == delivered


async def test_marking_read_with_a_huge_cursor_is_clamped_and_never_exceeds_last_seq(
    bed: Bed,
) -> None:
    ana, ben, conv = await connected(bed)
    await send_direct(bed, ben.id, conv, "uno")
    r = await ana.post(f"/conversations/{conv}/read", {"upToSeq": 2**53})
    assert r.status_code == 200 and r.json() == {"myReadSeq": 1, "unreadCount": 0}
    await send_direct(bed, ben.id, conv, "dos")
    detail = (await ana.get(f"/conversations/{conv}")).json()
    assert detail["myReadSeq"] == 1 and detail["unreadCount"] == 1  # a future message stays unread
