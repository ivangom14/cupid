"""«Descubrir Cupidos»: consent, rotation, caps and the live filter (contract 11 §2.3)."""

import uuid

import pytest

from cupid_api.modules.reputation.application import (
    operator,
    processing,
    rewards_service,
    service,
)
from cupid_api.modules.reputation.application.errors import ReputationError
from cupid_api.modules.reputation.domain.spotlight import with_overrides
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.matchmaking.helpers import Bed
from tests.reputation.db.helpers import cupid, ledger, rep_ctx, reward_policy, row, wins
from tests.safety.helpers import block_by_account, lift, restrict

pytestmark = pytest.mark.db


async def _opt(bed: Bed, who: uuid.UUID, join: bool = True) -> None:
    async with bed.sm() as s:
        await rewards_service.set_spotlight_participation(s, rep_ctx(bed), who, join, bed.now)


async def _rank(bed: Bed, who: uuid.UUID, join: bool) -> None:
    async with bed.sm() as s:
        await service.set_participation(s, rep_ctx(bed), who, join, bed.now)


async def _star(bed: Bed, name: str, *, join: bool = True, matches: int = 2) -> uuid.UUID:
    who = await cupid(bed, name)
    await wins(bed, who, matches)
    if join:
        await _opt(bed, who)
    return who


async def _build(bed: Bed) -> None:
    await processing.refresh_spotlight(bed.sm, rep_ctx(bed), bed.now, force=True)


async def _discover(bed: Bed, who: uuid.UUID):  # type: ignore[no-untyped-def]
    async with bed.sm() as s:
        return await rewards_service.discover(s, rep_ctx(bed), who, bed.now)


async def _names(bed: Bed, who: uuid.UUID) -> dict[str, list[str]]:
    page = await _discover(bed, who)
    return {x.id.value: sorted(i.first_name for i in x.items) for x in page.sections}


async def _card(bed: Bed, viewer: uuid.UUID, handle: uuid.UUID):  # type: ignore[no-untyped-def]
    async with bed.sm() as s:
        return await rewards_service.public_card(s, rep_ctx(bed), viewer, handle, bed.now)


def _slots(bed: Bed, **changes: int) -> None:
    ctx = rep_ctx(bed)
    ctx.rewards = with_overrides(ctx.rewards, version="rwd-test", **changes)


async def test_only_consenting_cupids_and_never_oneself(bed: Bed) -> None:
    reward_policy(bed)
    ada = await _star(bed, "Ada")
    bea = await _star(bed, "Bea")
    await _star(bed, "Cal", join=False)
    newcomer = await cupid(bed, "Dan")
    await _opt(bed, newcomer)  # consent without a reward
    empty = await _discover(bed, ada)
    assert not empty.available and empty.generated_at is None
    await _build(bed)
    assert await _names(bed, ada) == {"featured": ["Bea"]}
    page = await _discover(bed, ada)
    card = page.sections[0].items[0]
    assert card.level == 3 and card.recognitions == ["public_frame"]
    assert "good_eye" in card.featured_badges
    assert page.next_refresh_at is not None and page.generated_at is not None
    assert (page.next_refresh_at - page.generated_at).total_seconds() == 6 * 3600
    assert await _names(bed, newcomer) == {"featured": ["Ada", "Bea"]}
    async with bed.sm() as s:
        mine = await rewards_service.overview(s, rep_ctx(bed), bea, bed.now)
    assert mine.spotlight.featured_now == "featured" and mine.spotlight.missing == []
    await _opt(bed, bea, False)  # leaves at once, no rebuild needed
    assert await _names(bed, newcomer) == {"featured": ["Ada"]}
    assert [e.kind for e in await ledger(bed, bea) if e.kind.startswith("spotlight")] == [
        "spotlight_joined",
        "spotlight_left",
    ]


async def test_one_section_per_cupid_and_rising_takes_the_rest(bed: Bed) -> None:
    reward_policy(bed)
    _slots(bed, featured_slots=1, rising_slots=4)
    for name in ("Ada", "Bea", "Cal"):
        await _star(bed, name)
    viewer = await cupid(bed, "Vera")
    await _build(bed)
    names = await _names(bed, viewer)
    assert len(names["featured"]) == 1 and len(names["rising"]) == 2
    assert not set(names["featured"]) & set(names["rising"])


async def test_rotation_no_two_in_a_row_and_weekly_cap(bed: Bed) -> None:
    reward_policy(bed)
    _slots(bed, featured_slots=1, rising_slots=1, max_runs_per_week=2)
    viewer = await cupid(bed, "Vera")
    people = [await _star(bed, n) for n in ("Ada", "Bea", "Cal", "Dan")]
    seen: list[set[uuid.UUID]] = []
    for _ in range(5):
        await _build(bed)
        rows = await bed.sql(
            "SELECT account_id FROM reputation_spotlight_entries WHERE run_id ="
            " (SELECT max(id) FROM reputation_spotlight_runs)"
        )
        seen.append({r.account_id for r in rows})
        bed.h.clock.advance(hours=7)
    assert seen[0] | seen[1] == set(people) and not seen[0] & seen[1]  # rotation
    assert not seen[1] & seen[2]
    for person in people:
        assert sum(person in run for run in seen) == 2  # weekly cap, nobody gets more
    assert seen[4] == set()
    assert not (await _discover(bed, viewer)).available
    async with bed.sm() as s:
        stats = await operator.reward_stats(s, bed.now)
    assert stats["appearancesPerCupidLast7Days"] == {"2": 4} and stats["spotlightRuns"] == 5
    assert str(people[0]) not in str(stats)


async def test_live_filter_blocks_measures_profile_and_rewards(bed: Bed) -> None:
    reward_policy(bed)
    viewer = await cupid(bed, "Vera")
    ada, bea, cal, dan, eva, fer = [
        await _star(bed, n) for n in ("Ada", "Bea", "Cal", "Dan", "Eva", "Fer")
    ]
    await _build(bed)
    assert len((await _names(bed, viewer))["featured"]) == 6
    handle = (await row(bed, ada)).handle
    assert (await _card(bed, viewer, handle)).spotlight == "featured"
    await block_by_account(bed, viewer, ada)  # viewer blocked them
    await block_by_account(bed, bea, viewer)  # they blocked the viewer
    await restrict(bed, cal, RestrictionKind.EVALUATE)
    await bed.sql("UPDATE profiles SET first_name = NULL WHERE account_id = :a", a=dan)
    await operator.revoke_reward(
        bed.sm,
        rep_ctx(bed),
        eva,
        "level_spotlight",
        None,
        "fraud_confirmed",
        "ops",
        bed.now,
        confirm=True,
    )
    assert await _names(bed, viewer) == {"featured": ["Fer"]}
    with pytest.raises(ReputationError) as error:
        await _card(bed, viewer, handle)
    assert (error.value.status, error.value.code) == (404, "cupid_not_found")
    bed.h.clock.advance(days=31)  # the window is over: out without any process
    assert await _names(bed, viewer) == {}
    assert fer


async def test_a_suspension_leaves_and_comes_back(bed: Bed) -> None:
    reward_policy(bed)
    viewer = await cupid(bed, "Vera")
    ada = await _star(bed, "Ada")
    await _build(bed)
    measure = await restrict(bed, ada, RestrictionKind.SUSPENSION)
    assert await _names(bed, viewer) == {}
    await lift(bed, measure)
    assert await _names(bed, viewer) == {"featured": ["Ada"]}


async def test_refresh_period_retention_and_frozen_candidates(bed: Bed) -> None:
    reward_policy(bed)
    ada = await _star(bed, "Ada")
    ctx = rep_ctx(bed)
    assert await processing.refresh_spotlight(bed.sm, ctx, bed.now)
    assert not await processing.refresh_spotlight(bed.sm, ctx, bed.now)
    bed.h.clock.advance(hours=6)
    await restrict(bed, ada, RestrictionKind.EVALUATE)
    assert await processing.refresh_spotlight(bed.sm, ctx, bed.now)
    assert await bed.scalar("SELECT count(*) FROM reputation_spotlight_entries") == 1
    bed.h.clock.advance(days=40)
    await processing.refresh_spotlight(bed.sm, ctx, bed.now)
    assert await bed.scalar("SELECT count(*) FROM reputation_spotlight_runs") == 1


async def test_the_alias_is_shared_and_rotates_on_entering(bed: Bed) -> None:
    """«Descubrir» rotates the handle when coming from no public presence; the ranking rotates it
    on EVERY join (ADR 0025 §6, review C-02); leaving or toggling «Descubrir» while ranked keeps
    the shared handle."""
    reward_policy(bed)
    who = await _star(bed, "Ada", join=False)

    async def handle() -> uuid.UUID:
        value: uuid.UUID = (await row(bed, who)).handle
        return value

    start = await handle()
    await _opt(bed, who)
    first = await handle()
    assert first != start
    await _rank(bed, who, True)
    ranked = await handle()
    assert ranked != first
    await _opt(bed, who, False)
    await _opt(bed, who)
    await _rank(bed, who, False)
    assert await handle() == ranked
    await _opt(bed, who, False)
    await _rank(bed, who, True)
    assert await handle() not in (first, ranked)
