"""The notifier port: called only after the commit, only for new messages / moved cursors, and
never able to break the response."""

import uuid
from typing import Any

import pytest

from cupid_api.modules.chat.bootstrap import attach_notifier
from tests.chat.helpers import connected, read_direct, send, send_direct
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


class Recorder:
    def __init__(self, bed: Bed) -> None:
        self.bed = bed
        self.events: list[tuple[str, Any]] = []
        self.visible_at_notify: list[int] = []

    async def message_created(self, ref: Any, message: Any) -> None:
        # Proof of "after the commit": a separate session already sees the row.
        count = await self.bed.scalar(
            "SELECT count(*) FROM chat_messages WHERE id = :i", i=message.id
        )
        self.visible_at_notify.append(int(count))
        self.events.append(("message", (ref, message)))

    async def read_updated(self, ref: Any, reader_id: uuid.UUID, up_to: int, unread: int) -> None:
        self.events.append(("read", (reader_id, up_to, unread)))


class Exploding:
    async def message_created(self, ref: Any, message: Any) -> None:
        raise RuntimeError(f"boom {message.body}")

    async def read_updated(self, ref: Any, reader_id: uuid.UUID, up_to: int, unread: int) -> None:
        raise RuntimeError("boom")


async def test_message_events_fire_after_commit_and_not_for_replays(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    rec = Recorder(bed)
    attach_notifier(bed.h.app, rec)
    cid = uuid.uuid4()
    assert (await send(ana, conv, "hola", cid)).status_code == 201
    assert (await send(ana, conv, "hola", cid)).status_code == 200  # replay
    assert (await send(ana, conv, "x" * 3000)).status_code == 422  # refused
    assert [kind for kind, _ in rec.events] == ["message"]
    ref, message = rec.events[0][1]
    assert rec.visible_at_notify == [1]
    assert (message.seq, message.body, message.sender_side) == (1, "hola", ref.side_of(ana.id))
    assert set(ref.member_ids()) == {ana.id, ben.id} and str(ref.id) == conv


async def test_read_events_fire_only_when_the_cursor_moves(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    await send_direct(bed, ben.id, conv, "uno")
    await send_direct(bed, ben.id, conv, "dos")
    rec = Recorder(bed)
    attach_notifier(bed.h.app, rec)
    await read_direct(bed, ana.id, conv, 1)
    await read_direct(bed, ana.id, conv, 1)
    await read_direct(bed, ana.id, conv, 0)
    await read_direct(bed, ana.id, conv, 9)
    assert rec.events == [("read", (ana.id, 1, 1)), ("read", (ana.id, 2, 0))]


async def test_a_failing_notifier_never_affects_the_response_or_the_data(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    attach_notifier(bed.h.app, Exploding())
    r = await send(ana, conv, "SECRETO-123")
    assert r.status_code == 201 and r.json()["message"]["body"] == "SECRETO-123"
    assert (await ben.post(f"/conversations/{conv}/read", {"upToSeq": 1})).status_code == 200
    assert (await ben.get(f"/conversations/{conv}")).json()["myReadSeq"] == 1
