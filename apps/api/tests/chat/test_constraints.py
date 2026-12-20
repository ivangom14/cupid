"""Database-level guarantees of migration 0009 (the rules do not depend on the application)."""

import uuid

import pytest
import sqlalchemy as sa

from tests.chat.helpers import add_match
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _match(bed: Bed) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    a = await bed.person("Ana")
    b = await bed.person("Ben", gender="man", genders=("woman",))
    low, high = sorted((a, b))
    return await add_match(bed, a, b), low, high


async def _conversation(bed: Bed) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    match_id, low, high = await _match(bed)
    await bed.sql(
        "INSERT INTO chat_conversations (match_id, account_low, account_high, last_activity_at)"
        " VALUES (:m, :l, :h, now())",
        m=match_id,
        l=low,
        h=high,
    )
    return match_id, low, high


async def _fails(bed: Bed, sql: str, **params: object) -> None:
    with pytest.raises(sa.exc.IntegrityError):
        await bed.sql(sql, **params)


async def test_a_conversation_must_have_exactly_the_members_of_its_match(bed: Bed) -> None:
    match_id, low, high = await _match(bed)
    stranger = await bed.person("Zoe")
    insert = (
        "INSERT INTO chat_conversations (match_id, account_low, account_high, last_activity_at)"
        " VALUES (:m, :l, :h, now())"
    )
    await _fails(bed, insert, m=match_id, l=low, h=stranger)
    await _fails(bed, insert, m=match_id, l=high, h=low)  # canonical order
    await _fails(bed, insert, m=uuid.uuid4(), l=low, h=high)  # no match
    await bed.sql(insert, m=match_id, l=low, h=high)
    await _fails(bed, insert, m=match_id, l=low, h=high)  # one per match


async def test_messages_and_counters_are_constrained(bed: Bed) -> None:
    conv, _l, _h = await _conversation(bed)
    msg = (
        "INSERT INTO chat_messages (id, conversation_id, seq, sender_side, body, client_message_id)"
        " VALUES (gen_random_uuid(), :c, :s, :side, :b, :cid)"
    )
    cid = uuid.uuid4()
    await bed.sql(msg, c=conv, s=1, side="low", b="hola", cid=cid)
    await _fails(bed, msg, c=conv, s=1, side="high", b="hola", cid=uuid.uuid4())  # seq
    await _fails(bed, msg, c=conv, s=2, side="low", b="hola", cid=cid)  # client id per side
    await bed.sql(msg, c=conv, s=2, side="high", b="hola", cid=cid)  # other side may reuse it
    await _fails(bed, msg, c=conv, s=3, side="middle", b="hola", cid=uuid.uuid4())
    await _fails(bed, msg, c=conv, s=3, side="low", b="", cid=uuid.uuid4())
    await _fails(bed, msg, c=conv, s=3, side="low", b="x" * 2001, cid=uuid.uuid4())
    await _fails(bed, msg, c=conv, s=0, side="low", b="hola", cid=uuid.uuid4())
    await _fails(bed, msg, c=uuid.uuid4(), s=1, side="low", b="hola", cid=uuid.uuid4())
    await _fails(bed, "UPDATE chat_conversations SET low_read_seq = 5")  # beyond last_seq (0)
    await _fails(bed, "UPDATE chat_conversations SET low_unread = -1")
    await _fails(bed, "UPDATE chat_conversations SET last_seq = -1")


async def test_deleting_the_match_or_an_account_cascades_to_messages(bed: Bed) -> None:
    conv, low, _h = await _conversation(bed)
    await bed.sql(
        "INSERT INTO chat_messages (id, conversation_id, seq, sender_side, body, client_message_id)"
        " VALUES (gen_random_uuid(), :c, 1, 'low', 'hola', gen_random_uuid())",
        c=conv,
    )
    await bed.sql("DELETE FROM accounts WHERE id = :a", a=low)
    assert await bed.scalar("SELECT count(*) FROM chat_conversations") == 0
    assert await bed.scalar("SELECT count(*) FROM chat_messages") == 0
