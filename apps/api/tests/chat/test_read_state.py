"""Read cursors and unread counters: monotonic, own messages never count, consistent."""

import asyncio
import random
from typing import Any

import pytest

from cupid_api.modules.chat.application.reconcile import reconcile_counters
from tests.chat.helpers import connected, conversation_row, read_direct, send_direct
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _unread(user: Any, conv: str) -> int:
    return int((await user.get(f"/conversations/{conv}")).json()["unreadCount"])


async def _reconcile(bed: Bed) -> int:
    async with bed.sm() as s:
        changed = await reconcile_counters(s)
        await s.commit()
    return changed


async def test_own_messages_never_count_as_unread_and_the_other_side_does(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    for _ in range(3):
        await send_direct(bed, ana.id, conv, "de Ana")
    await send_direct(bed, ben.id, conv, "de Ben")
    assert await _unread(ana, conv) == 1
    assert await _unread(ben, conv) == 3
    row = await conversation_row(bed, conv)
    assert sorted((row.low_unread, row.high_unread)) == [1, 3]
    assert (await ana.get("/conversations/summary")).json() == {
        "unreadConversations": 1,
        "unreadMessages": 1,
    }
    assert (await ben.get("/conversations/summary")).json() == {
        "unreadConversations": 1,
        "unreadMessages": 3,
    }


async def test_the_read_cursor_only_moves_forward_and_updates_the_counter(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    for i in range(5):
        await send_direct(bed, ben.id, conv, f"m{i}")
    path = f"/conversations/{conv}/read"
    r = await ana.post(path, {"upToSeq": 2})
    assert r.status_code == 200 and r.json() == {"myReadSeq": 2, "unreadCount": 3}
    assert (await ana.post(path, {"upToSeq": 1})).json() == {"myReadSeq": 2, "unreadCount": 3}
    assert (await ana.post(path, {"upToSeq": 0})).json() == {"myReadSeq": 2, "unreadCount": 3}
    assert (await ana.post(path, {"upToSeq": 999})).json() == {"myReadSeq": 5, "unreadCount": 0}
    detail = (await ana.get(f"/conversations/{conv}")).json()
    assert (detail["myReadSeq"], detail["otherReadSeq"], detail["unreadCount"]) == (5, 0, 0)
    theirs = (await ben.get(f"/conversations/{conv}")).json()
    assert (theirs["myReadSeq"], theirs["otherReadSeq"], theirs["unreadCount"]) == (0, 5, 0)
    await send_direct(bed, ben.id, conv, "otro")
    assert await _unread(ana, conv) == 1


async def test_marking_read_without_a_change_writes_nothing(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    await send_direct(bed, ben.id, conv, "uno")
    await send_direct(bed, ben.id, conv, "dos")
    assert (await ana.post(f"/conversations/{conv}/read", {"upToSeq": 2})).status_code == 200
    before = await bed.sql("SELECT xmin::text AS x FROM chat_conversations")
    for up_to in (2, 1, 0, 2, 50):
        await ana.post(f"/conversations/{conv}/read", {"upToSeq": up_to})
    await ben.post(f"/conversations/{conv}/read", {"upToSeq": 0})
    after = await bed.sql("SELECT xmin::text AS x FROM chat_conversations")
    assert before[0].x == after[0].x


async def test_read_requests_are_validated(bed: Bed) -> None:
    ana, _ben, conv = await connected(bed)
    path = f"/conversations/{conv}/read"
    bodies: list[Any] = [
        {"upToSeq": -1},
        {"upToSeq": "x"},
        {},
        {"upToSeq": 1, "accountId": "x"},
        [],
        5,
    ]
    for body in bodies:
        assert (await ana.post(path, body)).status_code == 422, body


async def test_counters_stay_consistent_with_the_messages_under_mixed_load(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    rng = random.Random(9)  # noqa: S311  (deterministic test data)
    people = [ana.id, ben.id]
    for _ in range(40):
        who = rng.choice(people)
        if rng.random() < 0.65:
            await send_direct(bed, who, conv, "x")
        else:
            await read_direct(bed, who, conv, rng.randint(0, 45))
        assert await _reconcile(bed) == 0
    await asyncio.gather(
        *[send_direct(bed, ana.id if i % 2 else ben.id, conv, "c") for i in range(10)],
        *[read_direct(bed, who, conv, 100) for who in (ana.id, ben.id) for _ in range(3)],
    )
    assert await _reconcile(bed) == 0
    row = await conversation_row(bed, conv)
    assert 0 <= row.low_read_seq <= row.last_seq and 0 <= row.high_read_seq <= row.last_seq


async def test_reconcile_repairs_corrupted_counters(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    for _ in range(3):
        await send_direct(bed, ben.id, conv, "m")
    await send_direct(bed, ana.id, conv, "r")
    await read_direct(bed, ana.id, conv, 2)
    await bed.sql("UPDATE chat_conversations SET low_unread = 17, high_unread = 9, last_seq = 4")
    assert await _reconcile(bed) == 1
    assert await _reconcile(bed) == 0
    assert (await conversation_row(bed, conv)).last_seq == 4
    assert await _unread(ana, conv) == 1
    assert await _unread(ben, conv) == 1
