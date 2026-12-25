"""Sending with the in-memory provider: results, retries, receipts, chat, revalidation."""

from typing import Any

import pytest

from cupid_api.modules.notifications.application.dispatch import dispatch_due
from tests.chat.helpers import read_direct, send_direct
from tests.connections.factory import api_pair, decide_as
from tests.matchmaking.helpers import Bed
from tests.notifications.db.helpers import (
    deliver,
    deliveries,
    devices,
    do_capture,
    do_dispatch,
    do_process,
    do_receipts,
    events,
    fake,
    nctx,
    notes,
    queue_job,
    register,
    set_prefs,
    token,
    user,
)

pytestmark = pytest.mark.db


async def _one(bed: Bed, letter: str = "a") -> Any:
    ana = await user(bed, "ana")
    await register(ana, letter)
    await queue_job(bed, ana.id, "account.new_login")
    await do_process(bed)
    return ana


async def test_sent_then_accepted(bed: Bed) -> None:
    ana = await _one(bed)
    counts = await do_dispatch(bed)
    assert counts["sent"] == 1
    (message,) = fake(bed).sent
    assert message.token == token("a") and message.priority == "high"
    assert message.channel_id == "account"
    assert message.data["v"] == 1 and message.data["target"] == "account_sessions"
    assert message.data["nid"] == str((await notes(bed, ana.id))[0].id)
    (row,) = await deliveries(bed, ana.id)
    assert row.status == "sent" and row.ticket_id and row.sent_at
    assert (await do_receipts(bed))["accepted"] == 1
    assert (await deliveries(bed, ana.id))[0].status == "accepted"


async def test_temporary_failure_retries_then_gives_up(bed: Bed) -> None:
    ana = await _one(bed)
    fake(bed).outcomes[token("a")] = "temporary"
    assert (await do_dispatch(bed))["retry"] == 1
    (row,) = await deliveries(bed, ana.id)
    assert (row.status, row.attempts, row.outcome) == ("pending", 1, "http_503")
    assert (await do_dispatch(bed, 1))["retry"] == 0  # not due yet
    for wait in (31, 121, 601, 3601):
        await do_dispatch(bed, wait)
    (row,) = await deliveries(bed, ana.id)
    assert (row.status, row.attempts) == ("failed", 5)


async def test_permanent_and_provider_bug(bed: Bed) -> None:
    ana = await _one(bed)
    fake(bed).outcomes[token("a")] = "permanent"
    assert (await do_dispatch(bed))["failed"] == 1
    fake(bed).outcomes[token("a")] = "explode"
    await queue_job(bed, ana.id, "account.password_changed")
    await do_process(bed)
    assert (await do_dispatch(bed))["retry"] == 1
    assert (await deliveries(bed, ana.id))[1].outcome == "exception"


async def test_invalid_token_deactivates_the_device(bed: Bed) -> None:
    ana = await _one(bed)
    fake(bed).outcomes[token("a")] = "invalid_token"
    assert (await do_dispatch(bed))["invalid"] == 1
    assert (await devices(bed, ana.id))[0].status == "invalid"
    assert (await deliveries(bed, ana.id))[0].status == "invalid_token"


async def test_receipt_errors_and_missing_receipts(bed: Bed) -> None:
    ana = await _one(bed)
    await queue_job(bed, ana.id, "account.password_changed")
    await queue_job(bed, ana.id, "account.sessions_revoked")
    await do_process(bed)
    await do_dispatch(bed)
    tickets = [d.ticket_id for d in await deliveries(bed, ana.id)]
    fake(bed).receipt_outcomes = {tickets[0]: "permanent", tickets[1]: None, tickets[2]: "ok"}
    counts = await do_receipts(bed)
    assert (counts["failed"], counts["accepted"]) == (1, 1)
    assert [d.status for d in await deliveries(bed, ana.id)] == ["failed", "sent", "accepted"]
    counts = await do_receipts(bed, 24 * 60)
    assert counts["gave_up"] == 1
    row = (await deliveries(bed, ana.id))[1]
    assert row.status == "sent" and row.receipt_checked_at is not None


async def test_receipt_invalid_token(bed: Bed) -> None:
    ana = await _one(bed)
    await do_dispatch(bed)
    fake(bed).default_receipt = "invalid_token"
    assert (await do_receipts(bed))["invalid"] == 1
    assert (await devices(bed, ana.id))[0].status == "invalid"


async def test_stuck_processing_goes_back(bed: Bed) -> None:
    ana = await _one(bed)
    await bed.sql(
        "UPDATE notification_deliveries SET status = 'processing', claimed_at = :t", t=bed.now
    )
    assert (await do_dispatch(bed, 60))["sent"] == 0
    counts = await do_dispatch(bed, 6 * 60)
    assert (counts["reclaimed"], counts["sent"]) == (1, 1)
    assert (await deliveries(bed, ana.id))[0].status == "sent"


async def test_revoked_session_sends_nothing(bed: Bed) -> None:
    ana = await _one(bed)
    await bed.sql(
        "UPDATE auth_sessions SET revoked_at = now(), revoked_reason = 'logout' WHERE"
        " account_id = :a",
        a=ana.id,
    )
    assert (await do_dispatch(bed))["cancelled"] == 1
    assert fake(bed).sent == []
    assert (await devices(bed, ana.id))[0].status == "signed_out"


async def test_choices_and_expiry_are_checked_again_at_send_time(bed: Bed) -> None:
    ana = await _one(bed)
    await set_prefs(ana, pushMode="off")
    await do_dispatch(bed)
    assert (await deliveries(bed, ana.id))[0].outcome == "push_off"
    await set_prefs(ana, pushMode="generic")
    await queue_job(bed, ana.id, "account.password_changed")
    await do_process(bed)
    bed.h.clock.advance(days=2)
    await dispatch_due(bed.sm, nctx(bed), bed.now)
    assert (await deliveries(bed, ana.id))[1].outcome == "expired"
    assert fake(bed).sent == []


async def _chat(bed: Bed) -> tuple:  # type: ignore[type-arg]
    ana, ben, opp = await api_pair(bed)
    await register(ana, "a")
    await register(ben, "b")
    await decide_as(bed, opp, ana.id)
    match = (await decide_as(bed, opp, ben.id)).match_id
    await do_capture(bed)
    await do_process(bed)
    await do_dispatch(bed)
    fake(bed).sent.clear()
    return ana, ben, match


def _chat_sent(bed: Bed) -> list:  # type: ignore[type-arg]
    return [m for m in fake(bed).sent if m.data["kind"] == "chat.message"]


async def test_chat_read_before_the_grace_is_never_pushed(bed: Bed) -> None:
    ana, ben, match = await _chat(bed)
    await send_direct(bed, ana.id, match, "secreto")
    await do_capture(bed)
    await do_process(bed)
    await read_direct(bed, ben.id, match, 1)
    await do_dispatch(bed)
    assert _chat_sent(bed) == []
    (row,) = await deliveries(bed, ben.id, "chat.message")
    assert (row.status, row.outcome) == ("cancelled", "read")
    assert await notes(bed, ben.id, "chat.message") == []  # no in-app entry for messages


async def test_chat_grace_cooldown_and_grouping(bed: Bed) -> None:
    ana, ben, match = await _chat(bed)
    await send_direct(bed, ana.id, match, "secreto")
    await do_capture(bed)
    await do_process(bed)
    assert (await do_dispatch(bed, 5))["sent"] == 0  # still in the grace period
    assert (await do_dispatch(bed, 20))["sent"] == 1
    assert _chat_sent(bed)[0].body == "Tienes un mensaje nuevo"
    assert _chat_sent(bed)[0].thread_id == f"chat:{match}"
    for _ in range(2):
        await send_direct(bed, ana.id, match, "secreto")
        await do_capture(bed)
        await do_process(bed)
    assert (await do_dispatch(bed, 30))["sent"] == 0  # cooldown of the conversation
    assert (await do_dispatch(bed, 180))["sent"] == 1
    assert _chat_sent(bed)[1].body == "Tienes 3 mensajes nuevos"
    assert len(await deliveries(bed, ben.id, "chat.message")) == 2
    assert await deliveries(bed, ana.id, "chat.message") == []  # own messages never notify
    everything = str(fake(bed).sent) + str(await deliveries(bed)) + str(await events(bed))
    assert "secreto" not in everything


async def test_detailed_mode_uses_the_first_name_only_at_send_time(bed: Bed) -> None:
    ana, ben, match = await _chat(bed)
    await set_prefs(ben, pushMode="detailed")
    await send_direct(bed, ana.id, match, "secreto")
    await deliver(bed)
    (message,) = _chat_sent(bed)
    assert message.body == "Ana te ha escrito" and message.data["ref"] == str(match)
    assert "secreto" not in message.body
    stored = str(await deliveries(bed)) + str(await notes(bed)) + str(await events(bed))
    assert "Ana" not in stored and token("a") not in stored


async def test_chat_cancelled_if_the_conversation_is_gone(bed: Bed) -> None:
    ana, ben, match = await _chat(bed)
    await send_direct(bed, ana.id, match, "hola")
    await do_capture(bed)
    await do_process(bed)
    await bed.sql(
        "UPDATE matches SET status = 'ended', end_reason = 'ended_by_participant', ended_at ="
        " now() WHERE id = :m",
        m=match,
    )
    await do_dispatch(bed)
    assert _chat_sent(bed) == []
    assert (await deliveries(bed, ben.id, "chat.message"))[0].outcome == "unavailable"
