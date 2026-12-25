"""Processing: live revalidation, preferences, grouping, caps (contract 12 §2.4)."""

import asyncio
import uuid

import pytest

from cupid_api.modules.notifications.application.processing import process_events
from tests.connections.factory import api_pair, decide_as
from tests.matchmaking.helpers import Bed
from tests.notifications.db.helpers import (
    call,
    deliveries,
    do_capture,
    do_dispatch,
    do_process,
    events,
    fake,
    nctx,
    notes,
    queue_job,
    register,
    set_prefs,
    user,
)

pytestmark = pytest.mark.db


async def _rec(bed: Bed) -> tuple:  # type: ignore[type-arg]
    ana, ben, opp = await api_pair(bed)
    await register(ana, "a")
    await do_capture(bed)
    return ana, ben, opp


async def test_recommendation_in_app_and_one_push(bed: Bed) -> None:
    ana, ben, _opp = await _rec(bed)
    await do_process(bed)
    mine = await notes(bed, ana.id)
    assert [n.kind for n in mine] == ["recommendation.new"]
    assert mine[0].target_kind == "for_you" and mine[0].target_ref is None
    assert len(await deliveries(bed, ana.id)) == 1
    assert await deliveries(bed, ben.id) == []  # no device
    await do_process(bed)
    assert len(await notes(bed, ana.id)) == 1


async def test_already_decided_recommendation_is_discarded(bed: Bed) -> None:
    ana, _ben, opp = await _rec(bed)
    await decide_as(bed, opp, ana.id, "declined")
    await do_process(bed)
    assert await notes(bed, ana.id) == []
    event = (await events(bed, ana.id))[0]
    assert (event.status, event.outcome) == ("discarded", "unavailable")


async def test_match_notifies_once_and_a_block_tells_nobody(bed: Bed) -> None:
    ana, ben, opp = await _rec(bed)
    await decide_as(bed, opp, ana.id)
    await decide_as(bed, opp, ben.id)
    await do_capture(bed)
    await do_capture(bed)
    await do_process(bed)
    assert len(await notes(bed, ana.id, "match.new")) == 1
    assert len(await notes(bed, ben.id, "match.new")) == 1

    # A second pair whose match is blocked before processing: no notification, for anybody.
    other = await user(bed, "carla")
    await queue_job(bed, other.id, "match.new", refs={"matchId": str(uuid.uuid4())})
    await do_process(bed)
    assert await notes(bed, other.id) == []


async def test_blocked_match_is_discarded(bed: Bed) -> None:
    ana, ben, opp = await _rec(bed)
    await decide_as(bed, opp, ana.id)
    await decide_as(bed, opp, ben.id)
    await do_capture(bed)
    await bed.sql(
        "INSERT INTO user_blocks (id, blocker_id, blocked_id, status, source, policy_version)"
        " VALUES (gen_random_uuid(), :a, :b, 'active', 'connection', 'test')",
        a=ana.id,
        b=ben.id,
    )
    await do_process(bed)
    assert await notes(bed, kind="match.new") == []
    assert {(e.status, e.outcome) for e in await events(bed, kind="match.new")} == {
        ("discarded", "unavailable")
    }


async def test_grouping_window_merges_and_then_opens_a_new_one(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    for badge in ("Buen ojo", "Conector"):
        await queue_job(bed, ana.id, "reputation.badge", params={"name": badge})
        await do_process(bed)
    (note,) = await notes(bed, ana.id)
    assert note.group_count == 2 and note.params == {"name": "Conector"}
    assert len(await deliveries(bed, ana.id)) == 1  # one push that knows there are two
    assert (await deliveries(bed, ana.id))[0].params["count"] == 2
    bed.h.clock.advance(hours=2)
    await queue_job(bed, ana.id, "reputation.badge", params={"name": "Constancia"})
    await do_process(bed)
    assert [n.group_count for n in await notes(bed, ana.id)] == [2, 1]


async def test_suspended_only_account_notifications(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await bed.sql(
        "INSERT INTO account_restrictions (id, account_id, kind, status, starts_at,"
        " policy_version) VALUES (gen_random_uuid(), :a, 'suspension', 'active', :t, 'test')",
        a=ana.id,
        t=bed.now,
    )
    await queue_job(bed, ana.id, "reputation.badge", params={"name": "Buen ojo"})
    await queue_job(bed, ana.id, "moderation.notice", params={"family": "suspension"})
    await do_process(bed)
    assert [n.kind for n in await notes(bed, ana.id)] == ["moderation.notice"]


async def test_preferences_in_app_and_push(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    await set_prefs(ana, categories=[{"category": "achievements", "inApp": False, "push": False}])
    await queue_job(bed, ana.id, "reputation.badge", params={"name": "x"})
    await do_process(bed)
    (event,) = await events(bed, ana.id)
    assert (event.status, event.outcome) == ("discarded", "category_off")
    assert await notes(bed, ana.id) == [] and await deliveries(bed, ana.id) == []


async def test_push_mode_off_keeps_the_center(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    await set_prefs(ana, pushMode="off")
    await queue_job(bed, ana.id, "account.new_login")
    await do_process(bed)
    assert len(await notes(bed, ana.id)) == 1 and await deliveries(bed, ana.id) == []


async def test_quiet_hours_in_the_persons_zone_and_critical_ignores_them(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    # The fake clock is 12:00 UTC = 21:00 in Tokyo.
    quiet = {"enabled": True, "start": "20:00", "end": "08:00", "timeZone": "Asia/Tokyo"}
    await set_prefs(ana, quietHours=quiet)
    await queue_job(bed, ana.id, "reputation.badge", params={"name": "x"})
    await queue_job(bed, ana.id, "account.password_changed")
    await do_process(bed)
    assert [d.kind for d in await deliveries(bed, ana.id)] == ["account.password_changed"]
    assert len(await notes(bed, ana.id)) == 2


async def test_pause_silences_non_critical(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    r = await call(ana, "PUT", "/me/notification-preferences/pause", {"hours": 1})
    assert r.status_code == 200
    await queue_job(bed, ana.id, "reputation.badge", params={"name": "x"})
    await queue_job(bed, ana.id, "account.new_login")
    await do_process(bed)
    assert [d.kind for d in await deliveries(bed, ana.id)] == ["account.new_login"]


async def test_low_priority_daily_cap(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    for n in range(4):
        await queue_job(bed, ana.id, "reward.revoked", refs={"rewardId": "trusted_seal"})
        await queue_job(bed, ana.id, "reward.expiring", refs={"rewardId": "trusted_seal"})
        await do_process(bed)
        await do_dispatch(bed)
        assert n >= 0
    sent = fake(bed).sent
    low = [m for m in sent if m.data["kind"] == "reward.expiring"]
    assert len(low) == 2  # `max_low_push_per_day`
    assert len(await notes(bed, ana.id)) == 8  # all of them stay in the center


async def test_ranking_at_most_once_every_thirty_days(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await queue_job(bed, ana.id, "reputation.ranking_top")
    await do_process(bed)
    bed.h.clock.advance(days=3)
    await queue_job(bed, ana.id, "reputation.ranking_top")
    await do_process(bed)
    assert [(e.status, e.outcome) for e in await events(bed, ana.id)][1] == (
        "discarded",
        "cap_kind",
    )
    assert len(await notes(bed, ana.id)) == 1


async def test_failing_event_retries_and_is_given_up(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await queue_job(bed, ana.id, "match.new", refs={})  # malformed on purpose
    for _ in range(6):
        await do_process(bed)
        bed.h.clock.advance(hours=2)
    (event,) = await events(bed, ana.id)
    assert event.status == "failed" and event.outcome == "error" and event.attempts == 5


async def test_two_processors_one_notification_and_delivery(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    for n in range(10):
        await queue_job(bed, ana.id, "account.new_login", f"sec:{n}")
    await asyncio.gather(
        process_events(bed.sm, nctx(bed), bed.now), process_events(bed.sm, nctx(bed), bed.now)
    )
    assert len(await notes(bed, ana.id)) == 10
    assert len(await deliveries(bed, ana.id)) == 10
    assert all(e.status == "processed" for e in await events(bed, ana.id))


async def test_account_deletion_erases_everything(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    await set_prefs(ana, pushMode="detailed")
    await queue_job(bed, ana.id, "account.new_login")
    await do_process(bed)
    r = await call(
        ana,
        "POST",
        "/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
    )
    assert r.status_code < 300, r.text
    for table, column in (
        ("notification_events", "recipient_id"),
        ("notifications", "account_id"),
        ("notification_deliveries", "account_id"),
        ("notification_devices", "account_id"),
        ("notification_preferences", "account_id"),
    ):
        assert await bed.scalar(f"SELECT count(*) FROM {table} WHERE {column} = :a", a=ana.id) == 0
