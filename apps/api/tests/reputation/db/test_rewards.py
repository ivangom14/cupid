"""Granting, states, expiry, revocation and freezing of rewards (contract 11 §2.2)."""

import asyncio
import uuid

import pytest

from cupid_api.modules.reputation.application import (
    operator,
    processing,
    rewards_service,
    service,
)
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.matchmaking.helpers import Bed
from tests.reputation.db.helpers import (
    cupid,
    grants,
    ledger,
    recompute,
    rep_ctx,
    reward_policy,
    wins,
)
from tests.safety.helpers import lift, restrict

pytestmark = pytest.mark.db


async def _overview(bed: Bed, who: uuid.UUID):  # type: ignore[no-untyped-def]
    async with bed.sm() as s:
        return await rewards_service.overview(s, rep_ctx(bed), who, bed.now)


async def _states(bed: Bed, who: uuid.UUID) -> dict[str, str]:
    return {i.id: i.state.value for i in (await _overview(bed, who)).items}


async def _revoke(bed: Bed, who: uuid.UUID, reward: str, confirm: bool, **kw: str) -> int:
    return await operator.revoke_reward(
        bed.sm,
        rep_ctx(bed),
        who,
        reward,
        kw.get("occurrence"),
        kw.get("reason", "fraud_confirmed"),
        "ops",
        bed.now,
        confirm=confirm,
    )


async def test_reaching_a_level_grants_the_frame_and_one_window(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await recompute(bed, who)
    assert await grants(bed, who) == {}
    empty = await _overview(bed, who)
    assert empty.unlocked_count == 0 and empty.next_reward == "featured_frame"
    await wins(bed, who, 2)
    got = await grants(bed, who)
    assert set(got) == {
        ("featured_frame", "once"),
        ("level_spotlight", "level-3"),
        ("rising_spotlight", "once"),
    }
    frame, window = got["featured_frame", "once"], got["level_spotlight", "level-3"]
    assert frame.ends_at is None and frame.starts_at is None
    assert (window.ends_at - window.starts_at).days == 30
    view = await _overview(bed, who)
    assert await _states(bed, who) == {
        "featured_frame": "unlocked",
        "trusted_seal": "locked",
        "level_spotlight": "active",
        "rising_spotlight": "active",
        "sustained_quality": "locked",
    }
    assert (view.active_count, view.unlocked_count) == (2, 3)
    assert view.next_reward == "trusted_seal" and len(view.celebrate) == 3
    assert view.spotlight.eligible_sections == ["featured", "rising"]
    assert view.spotlight.missing == ["participation"]
    assert [e.detail["reward"] for e in await ledger(bed, who, "reward_granted")] == [
        "featured_frame",
        "level_spotlight",
        "rising_spotlight",
    ]


async def test_recalculating_again_or_concurrently_never_duplicates(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await wins(bed, who, 2)
    await asyncio.gather(*(recompute(bed, who) for _ in range(4)))
    await operator.reprocess(bed.sm, rep_ctx(bed), bed.now, everyone=True)
    await processing.run_once(bed.sm, rep_ctx(bed), bed.now)
    assert len(await grants(bed, who)) == 3
    assert len(await ledger(bed, who, "reward_granted")) == 3


async def test_conditional_follows_the_level_and_permanent_stays(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await wins(bed, who, 4)
    # Jumping straight to level 5 gives ONE window (the current level).
    assert {k for k in await grants(bed, who) if k[0] == "level_spotlight"} == {
        ("level_spotlight", "level-5")
    }
    assert (await _states(bed, who))["trusted_seal"] == "active"
    reward_policy(bed, expert=20, trusted=30)  # the level stops holding
    await recompute(bed, who)
    assert (await _states(bed, who))["trusted_seal"] == "active"  # hysteresis
    bed.h.clock.advance(days=15)
    await recompute(bed, who)
    states = await _states(bed, who)
    assert states["trusted_seal"] == "inactive" and states["featured_frame"] == "unlocked"
    reward_policy(bed)  # recovered
    await recompute(bed, who)
    assert (await _states(bed, who))["trusted_seal"] == "active"
    # Losing and regaining a level opens no new window.
    assert [k for k in await grants(bed, who) if k[0] == "level_spotlight"] == [
        ("level_spotlight", "level-5")
    ]


async def test_a_new_level_opens_its_own_window(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await wins(bed, who, 2)
    bed.h.clock.advance(days=1)
    await wins(bed, who, 1)
    windows = {k[1] for k in await grants(bed, who) if k[0] == "level_spotlight"}
    assert windows == {"level-3", "level-4"}
    item = next(i for i in (await _overview(bed, who)).items if i.id == "level_spotlight")
    assert item.times_unlocked == 2 and item.current is not None
    assert item.current.occurrence == "level-4"  # the longest running one


async def test_windows_expire_without_opening_the_app(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await wins(bed, who, 2)
    bed.h.clock.advance(days=15)
    assert await processing.expire(bed.sm, rep_ctx(bed), bed.now) == 1
    assert await processing.expire(bed.sm, rep_ctx(bed), bed.now) == 0
    got = await grants(bed, who)
    assert got["rising_spotlight", "once"].expired_at is not None
    assert got["level_spotlight", "level-3"].expired_at is None
    assert [e.detail["reward"] for e in await ledger(bed, who, "reward_expired")] == [
        "rising_spotlight"
    ]
    assert (await _states(bed, who))["rising_spotlight"] == "expired"
    await recompute(bed, who)
    assert len(await grants(bed, who)) == 3


async def test_operator_revocation_is_a_dry_run_and_final(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await wins(bed, who, 2)
    assert await _revoke(bed, who, "featured_frame", False) == 1
    assert (await grants(bed, who))["featured_frame", "once"].revoked_at is None
    assert await _revoke(bed, who, "featured_frame", True, reason="technical_error") == 1
    assert await _revoke(bed, who, "featured_frame", True) == 0
    assert await _revoke(bed, who, "level_spotlight", True, occurrence="level-9") == 0
    await recompute(bed, who)
    row = (await grants(bed, who))["featured_frame", "once"]
    assert (row.revoke_reason, row.revoked_by) == ("technical_error", "cli:ops")
    view = await _overview(bed, who)
    item = next(i for i in view.items if i.id == "featured_frame")
    assert item.state == "revoked" and item.current is not None
    assert item.current.revoke_reason == "technical_error" and item.times_unlocked == 0
    for bad in ({"reason": "because"}, {}):
        with pytest.raises(ValueError):
            await _revoke(bed, who, "featured_frame" if bad else "nope", True, **bad)


async def test_a_badge_revoked_for_fraud_takes_its_rewards_and_cools_down(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await wins(bed, who, 2)
    ctx = rep_ctx(bed)
    assert await operator.revoke_badge(
        bed.sm, ctx, who, "good_eye", "fraud_confirmed", "ops", bed.now, confirm=True
    )
    got = await grants(bed, who)
    assert got["rising_spotlight", "once"].revoke_reason == "badge_revoked"
    assert got["featured_frame", "once"].revoked_at is None
    view = await _overview(bed, who)
    item = next(i for i in view.items if i.id == "rising_spotlight")
    assert item.current is not None and item.current.revoke_reason == "integrity_review"
    # During the cooldown nothing new is granted, and nothing is announced as «available».
    await wins(bed, who, 1)
    assert ("level_spotlight", "level-4") not in await grants(bed, who)
    held = await _overview(bed, who)
    assert held.next_reward is None and held.on_hold and not held.paused  # review C-03
    bed.h.clock.advance(days=91)
    await recompute(bed, who)
    got = await grants(bed, who)
    assert ("level_spotlight", "level-4") in got
    assert got["rising_spotlight", "once"].revoked_at is not None  # never re-granted
    assert not (await _overview(bed, who)).on_hold


async def test_sustained_quality_is_lost_with_a_fraudulent_badge(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await wins(bed, who, 12)
    assert ("sustained_quality", "once") not in await grants(bed, who)
    bed.h.clock.advance(days=91)
    await recompute(bed, who)
    assert ("sustained_quality", "once") in await grants(bed, who)
    await operator.revoke_badge(
        bed.sm, rep_ctx(bed), who, "sharp", "fraud_confirmed", "ops", bed.now, confirm=True
    )
    assert (await grants(bed, who))["sustained_quality", "once"].revoke_reason == "badge_revoked"
    # Review C-04: a reward needing a revoked badge is never proposed as the next one.
    bed.h.clock.advance(days=91)
    assert (await _overview(bed, who)).next_reward != "sustained_quality"


@pytest.mark.parametrize("kind", [RestrictionKind.EVALUATE, RestrictionKind.SUSPENSION])
async def test_a_measure_pauses_and_grants_nothing(bed: Bed, kind: RestrictionKind) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    await wins(bed, who, 2)
    measure = await restrict(bed, who, kind)
    await wins(bed, who, 1)
    assert len(await grants(bed, who)) == 3
    if kind == RestrictionKind.EVALUATE:  # a suspension never reaches the routes
        view = await _overview(bed, who)
        assert view.paused and view.next_reward is None and view.celebrate == []
        assert {i.state.value for i in view.items} == {"paused", "locked"}
        assert "paused" in view.spotlight.missing
    await lift(bed, measure)
    await recompute(bed, who)
    assert ("level_spotlight", "level-4") in await grants(bed, who)
    assert not (await _overview(bed, who)).paused


async def test_reading_never_grants_what_is_queued(bed: Bed) -> None:
    reward_policy(bed)
    who = await cupid(bed)
    async with bed.sm() as s:
        await service.my_reputation(s, rep_ctx(bed), who, bed.now)
    await wins(bed, who, 0)
    from tests.reputation.db.helpers import outcome

    await outcome(bed, who, "match")
    await outcome(bed, who, "match")
    assert (await _overview(bed, who)).unlocked_count == 0
    await processing.sweep(bed.sm, rep_ctx(bed), bed.now, force=True)
    await processing.process_dirty(bed.sm, rep_ctx(bed), bed.now)
    assert (await _overview(bed, who)).unlocked_count == 3
