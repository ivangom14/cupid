"""Capture of real facts from the other modules' outboxes (contract 12 §2.3)."""

import uuid
from datetime import timedelta

import pytest

from tests.chat.helpers import send_direct
from tests.connections.factory import api_pair, decide_as
from tests.matchmaking.helpers import Bed
from tests.notifications.db.helpers import do_capture, events, user
from tests.reputation.db.helpers import account

pytestmark = pytest.mark.db


async def _ledger(bed: Bed, who: uuid.UUID, kind: str, detail: str) -> None:
    await bed.sql(
        "INSERT INTO reputation_ledger (account_id, kind, detail, actor, policy_version,"
        " occurred_at) VALUES (:a, :k, CAST(:d AS jsonb), 'system', 'rep-1', :t)",
        a=who,
        k=kind,
        d=detail,
        t=bed.now,
    )


async def test_recommendation_match_and_cupid_impact(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    await do_capture(bed)
    recs = await events(bed, kind="recommendation.new")
    assert {e.recipient_id for e in recs} == {ana.id, ben.id}
    assert {e.dedupe_key for e in recs} == {f"rec:{opp.rec[ana.id]}", f"rec:{opp.rec[ben.id]}"}
    await decide_as(bed, opp, ana.id)
    receipt = await decide_as(bed, opp, ben.id)
    assert receipt.match_id is not None
    await do_capture(bed)
    matches = await events(bed, kind="match.new")
    assert {e.recipient_id for e in matches} == {ana.id, ben.id}
    impact = await events(bed, kind="cupid.impact")
    assert {e.recipient_id for e in impact} == set(opp.cupids)
    # The Cupid gets neither the match id nor anything about the two people.
    assert all(e.refs == {} and e.params == {} for e in impact)
    # Daily digest, never immediate (review C-04): the match must not be dated by the notice.
    assert all(e.next_attempt_at >= bed.now + timedelta(hours=6) for e in impact)
    assert all(e.next_attempt_at.hour == 18 for e in impact)
    total = len(await events(bed))
    await do_capture(bed)
    assert len(await events(bed)) == total  # reading again is harmless


async def test_a_row_committed_late_with_a_lower_id_is_still_captured(bed: Bed) -> None:
    ana, _ben, _opp = await api_pair(bed)
    await do_capture(bed)
    before = len(await events(bed))
    # The cursor moved past a row that only now becomes visible (same instant: overlap window).
    await bed.sql(
        "UPDATE notification_cursors SET position = position + 1000 WHERE source ="
        " 'connection_events'"
    )
    await bed.sql("DELETE FROM notification_events")
    await do_capture(bed)
    assert len(await events(bed)) == before
    bed.h.clock.advance(minutes=5)  # outside the window: nothing older than the cursor
    await bed.sql("DELETE FROM notification_events")
    await do_capture(bed)
    assert await events(bed, ana.id) == []


async def test_cursors_start_at_the_end_of_each_source(bed: Bed) -> None:
    await api_pair(bed)
    await bed.sql("DELETE FROM notification_cursors")
    await do_capture(bed)
    assert await events(bed) == []  # the past is not notified, not even inside the overlap


async def test_chat_only_the_recipient_and_never_the_sender(bed: Bed) -> None:
    ana, ben, opp = await api_pair(bed)
    await decide_as(bed, opp, ana.id)
    match = (await decide_as(bed, opp, ben.id)).match_id
    await send_direct(bed, ana.id, match, "secreto-uno")
    await do_capture(bed)
    chats = await events(bed, kind="chat.message")
    assert [e.recipient_id for e in chats] == [ben.id]
    assert chats[0].dedupe_key == f"chat:{match}:{ben.id}:1"
    assert chats[0].refs == {"matchId": str(match), "seq": 1, "unread": 1}
    assert "secreto" not in str(chats[0])
    # Ben answers without reading: Ana is told, Ben (the author) is not told about his own.
    await send_direct(bed, ben.id, match, "secreto-dos")
    await do_capture(bed)
    chats = await events(bed, kind="chat.message")
    assert [e.recipient_id for e in chats] == [ben.id, ana.id]


async def test_reputation_ledger(bed: Bed) -> None:
    who = await account(bed)
    await _ledger(bed, who, "level_changed", '{"from": 2, "to": 3}')
    await _ledger(bed, who, "level_changed", '{"from": 3, "to": 2}')  # demotion: silent
    await _ledger(bed, who, "level_changed", '{"from": null, "to": 1}')
    await _ledger(bed, who, "badge_granted", '{"badge": "good_eye"}')
    await _ledger(bed, who, "reward_granted", '{"reward": "level_spotlight", "occurrence": "l-3"}')
    await _ledger(bed, who, "reward_revoked", '{"reward": "trusted_seal", "occurrence": "once"}')
    await _ledger(bed, who, "score_changed", '{"band": 1}')
    await bed.sql(
        "INSERT INTO reputation_rewards (id, account_id, reward_id, occurrence, unlocked_at,"
        " starts_at, ends_at, catalog_version, policy_version) VALUES (gen_random_uuid(), :a,"
        " 'level_spotlight', 'l-3', :t, :t, CAST(:t AS timestamptz) + interval '30 days',"
        " 'rewards-1', 'rwd-1')",
        a=who,
        t=bed.now,
    )
    await do_capture(bed)
    found = {e.kind: e for e in await events(bed, who)}
    assert set(found) == {
        "reputation.level_up",
        "reputation.badge",
        "reward.unlocked",
        "reward.revoked",
    }
    assert found["reputation.level_up"].dedupe_key == f"level:{who}:3"
    assert found["reputation.level_up"].params == {"name": "Cupido destacado"}
    assert found["reputation.badge"].dedupe_key == f"badge:{who}:good_eye"
    assert found["reward.unlocked"].params["until"] == "2027-01-08"
    assert found["reward.revoked"].refs == {"rewardId": "trusted_seal"}
    # The same level again (lost and regained) is not queued twice.
    await _ledger(bed, who, "level_changed", '{"from": 2, "to": 3}')
    await do_capture(bed)
    assert len(await events(bed, who, "reputation.level_up")) == 1


async def test_reward_about_to_expire(bed: Bed) -> None:
    who = await account(bed)
    for days, reward in ((1, "level_spotlight"), (10, "rising_spotlight")):
        await bed.sql(
            "INSERT INTO reputation_rewards (id, account_id, reward_id, occurrence, unlocked_at,"
            " starts_at, ends_at, catalog_version, policy_version) VALUES (gen_random_uuid(),"
            " :a, :r, 'once', :t, :t, CAST(:t AS timestamptz) + make_interval(days => :d),"
            " 'rewards-1', 'rwd-1')",
            a=who,
            r=reward,
            d=days,
            t=bed.now,
        )
    await do_capture(bed)
    found = await events(bed, who, "reward.expiring")
    assert [e.refs["rewardId"] for e in found] == ["level_spotlight"]
    bed.h.clock.advance(minutes=11)
    await do_capture(bed)
    assert len(await events(bed, who, "reward.expiring")) == 1


async def test_ranking_top_only_on_entering(bed: Bed) -> None:
    who = await account(bed)
    handle = uuid.uuid4()
    await bed.sql(
        "INSERT INTO cupid_reputation (account_id, handle, ranking_opt_in, policy_version,"
        " catalog_version) VALUES (:a, :h, true, 'rep-1', 'badges-1')",
        a=who,
        h=handle,
    )

    async def run() -> None:
        run_id = await bed.scalar(
            "INSERT INTO reputation_ranking_runs (generated_at, policy_version, eligible,"
            " available) VALUES (:t, 'rep-1', 5, true) RETURNING id",
            t=bed.now,
        )
        await bed.sql(
            "INSERT INTO reputation_ranking_entries (run_id, account_id, position, handle, band,"
            " band_since, level, tier) VALUES (:r, :a, 2, :h, 1, :t, 3, 'good')",
            r=run_id,
            a=who,
            h=handle,
            t=bed.now,
        )

    await run()
    await do_capture(bed)
    await run()  # still there: not an entrance
    await do_capture(bed)
    assert len(await events(bed, who, "reputation.ranking_top")) == 1


async def test_security_events_new_login_only_with_a_previous_session(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await do_capture(bed)
    assert await events(bed, ana.id) == []
    assert (await bed.h.login("ana@example.com")).status_code == 200
    await do_capture(bed)
    assert [e.kind for e in await events(bed, ana.id)] == ["account.new_login"]
    r = await bed.h.post("/api/v1/account/sessions/revoke-others", token=ana.token)
    assert r.status_code == 204, r.text
    await do_capture(bed)
    kinds = [e.kind for e in await events(bed, ana.id)]
    assert "account.sessions_revoked" in kinds


async def test_first_login_of_an_account_is_not_news(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await bed.sql("DELETE FROM auth_sessions WHERE account_id = :a", a=ana.id)
    assert (await bed.h.login("ana@example.com")).status_code == 200
    await do_capture(bed)
    assert await events(bed, ana.id) == []


async def test_moderation_measures_and_appeals(bed: Bed) -> None:
    ana = await user(bed, "ana")

    async def action(kind: str, status: str) -> uuid.UUID:
        action_id = uuid.uuid4()
        await bed.sql(
            "INSERT INTO moderation_actions (id, account_id, kind, reason_code, status,"
            " starts_at, policy_version, created_at) VALUES (:i, :a, :k, 'harassment', :s, :t,"
            " 'mod-1', :t)",
            i=action_id,
            a=ana.id,
            k=kind,
            s=status,
            t=bed.now,
        )
        return action_id

    warning = await action("warning", "completed")
    await action("no_violation", "completed")
    await action("permanent_disable", "completed")
    await bed.sql(
        "INSERT INTO moderation_appeals (id, action_id, account_id, operation_id, status,"
        " statement, resolved_at) VALUES (gen_random_uuid(), :x, :a, gen_random_uuid(),"
        " 'rejected', 'texto privado', :t)",
        x=warning,
        a=ana.id,
        t=bed.now,
    )
    await do_capture(bed)
    found = await events(bed, ana.id)
    assert sorted(e.kind for e in found) == ["moderation.appeal_resolved", "moderation.notice"]
    notice = next(e for e in found if e.kind == "moderation.notice")
    assert notice.dedupe_key == f"measure:{warning}" and notice.params == {"family": "warning"}
    assert "privado" not in str(found) and "harassment" not in str(found)


async def test_deleted_accounts_get_nothing(bed: Bed) -> None:
    ana, ben, _opp = await api_pair(bed)
    await bed.sql(
        "UPDATE accounts SET status = 'deleted', email = NULL, birth_date = NULL, deleted_at ="
        " now() WHERE id = :a",
        a=ana.id,
    )
    await do_capture(bed)
    assert {e.recipient_id for e in await events(bed)} == {ben.id}


async def test_facts_beyond_the_capture_horizon_are_never_captured(bed: Bed) -> None:
    """An old window re-read after its events were purged must not notify twice (C-01)."""
    ana = await user(bed, "ana")
    await do_capture(bed)  # the cursors exist
    old = bed.now - timedelta(days=40)
    await bed.sql(
        "INSERT INTO moderation_actions (id, account_id, kind, reason_code, status,"
        " starts_at, policy_version, created_at) VALUES (gen_random_uuid(), :a, 'warning',"
        " 'harassment', 'completed', :t, 'mod-1', :t)",
        a=ana.id,
        t=old,
    )
    await bed.sql(
        "UPDATE notification_cursors SET position_at = :t, floor_at = :f WHERE source ="
        " 'moderation_actions'",
        t=old,
        f=old - timedelta(days=1),
    )
    await do_capture(bed)
    assert await events(bed, ana.id) == []
