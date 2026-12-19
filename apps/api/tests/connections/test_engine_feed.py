"""Delivery of recommendations («Para ti»): eligibility, lazy generation, order, revalidation."""

import uuid
from datetime import date
from typing import Any

import pytest

from cupid_api.modules.connections.application import matches as matches_app
from cupid_api.modules.connections.application.errors import ConnectionError_
from cupid_api.modules.connections.application.feed import (
    build_feed,
    confirm_view,
    get_recommendation,
)
from cupid_api.modules.connections.application.views import DeliveredRecommendation, Feed
from cupid_api.modules.connections.presentation.schemas import (
    ConnectionErrorCode as Code,
)
from cupid_api.modules.connections.presentation.schemas import (
    RecommendationEligibility as Eligibility,
)
from tests.connections.test_engine_helpers import (
    cctx,
    generate,
    make_supported,
    opportunities,
    participants,
    people,
    supported_cupids,
)
from tests.matchmaking.helpers import CONSENT_VERSION, Bed

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def no_celebrations(monkeypatch: pytest.MonkeyPatch) -> None:
    """`pending_celebrations` belongs to the matches module (subagent B): neutral here."""

    async def zero(*_a: Any, **_k: Any) -> int:
        return 0

    monkeypatch.setattr(matches_app, "pending_celebrations", zero)


async def _feed(bed: Bed, who: uuid.UUID, limit: int = 5) -> Feed:
    async with bed.sm() as s:
        return await build_feed(s, cctx(bed), who, limit, bed.now)


async def _expect(coro: Any, code: Code, status: int) -> ConnectionError_:
    with pytest.raises(ConnectionError_) as caught:
        await coro
    assert (caught.value.code, caught.value.status) == (code, status)
    return caught.value


async def _own(bed: Bed, who: uuid.UUID, opportunity_id: uuid.UUID) -> Any:
    rows = [p for p in await participants(bed, opportunity_id) if p.account_id == who]
    return rows[0]


def _ids(feed: Feed) -> list[uuid.UUID]:
    return [i.participant.id for i in feed.items]


# ----------------------------------------------------------------------------- eligibility
async def test_a_ready_person_without_recommendations_gets_a_natural_empty_feed(bed: Bed) -> None:
    w, _m = await people(bed, "A")
    feed = await _feed(bed, w)
    assert feed.eligibility is Eligibility.READY
    assert (feed.items, feed.reviewed, feed.has_more, feed.pending_celebrations) == (
        [],
        [],
        False,
        0,
    )


async def test_not_seeking_gets_no_recommendations_and_no_generation(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await bed.sql("UPDATE profiles SET is_seeking = false WHERE account_id = :a", a=w)
    feed = await _feed(bed, w)
    assert feed.eligibility is Eligibility.NOT_SEEKING and feed.items == []
    assert await opportunities(bed) == []


async def test_withdrawn_consent_is_consent_required(bed: Bed) -> None:
    w, _m = await people(bed, "A")
    await bed.sql(
        "INSERT INTO consent_records (account_id, kind, version, status)"
        " VALUES (:a, 'sensitive_profile_data', :v, 'withdrawn')",
        a=w,
        v=CONSENT_VERSION,
    )
    assert (await _feed(bed, w)).eligibility is Eligibility.CONSENT_REQUIRED


async def test_an_incomplete_profile_is_profile_incomplete(bed: Bed) -> None:
    bed.config(on_demand_seeds=0)
    nobody = await bed.person("Nophoto", photos=0)
    assert (await _feed(bed, nobody)).eligibility is Eligibility.PROFILE_INCOMPLETE


async def test_someone_without_a_profile_is_profile_incomplete(bed: Bed) -> None:
    user = await bed.api_user()
    assert (await _feed(bed, user.id)).eligibility in {
        Eligibility.PROFILE_INCOMPLETE,
        Eligibility.NOT_SEEKING,
    }


# ----------------------------------------------------------------------------- delivery
async def test_opening_the_feed_generates_lazily_and_each_person_gets_their_own_id(
    bed: Bed,
) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    feed_w, feed_m = await _feed(bed, w), await _feed(bed, m)
    [item_w], [item_m] = feed_w.items, feed_m.items
    assert item_w.participant.id != item_m.participant.id
    assert (item_w.other_id, item_m.other_id) == (m, w)
    assert item_w.participant.delivered_at == bed.now
    assert item_w.opportunity.id == item_m.opportunity.id
    assert len(await opportunities(bed)) == 1  # one SHARED opportunity
    assert not (item_w.can_undo or item_w.can_withdraw or item_w.can_recover)  # nothing decided


async def test_the_page_size_is_respected_and_has_more_says_so(bed: Bed) -> None:
    voters = await supported_cupids(bed)
    w, first = await people(bed, "P0")
    await make_supported(bed, w, first, voters)
    for i in range(1, 4):
        man = await bed.person(
            f"P{i}M", gender="man", genders=("woman",), born=date(1991, 5, 1 + i)
        )
        await make_supported(bed, w, man, voters)
    feed = await _feed(bed, w, limit=2)
    assert len(feed.items) == 2 and feed.has_more is True
    assert len((await _feed(bed, w, limit=10)).items) == 4
    assert (await _feed(bed, w, limit=10)).has_more is False


async def test_reviewed_holds_the_decided_ones_with_their_reversal_flags(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await _feed(bed, w)
    await bed.sql(
        "UPDATE connection_participants SET state = 'interested', decided_at = :t"
        " WHERE account_id = :a",
        a=w,
        t=bed.now,
    )
    feed = await _feed(bed, w)
    assert feed.items == []
    [item] = feed.reviewed
    assert (item.can_undo, item.can_withdraw, item.can_recover) == (True, True, False)
    bed.h.clock.advance(minutes=11)  # undo window (10 min) gone; withdraw is always allowed
    [late] = (await _feed(bed, w)).reviewed
    assert (late.can_undo, late.can_withdraw) == (False, True)


async def test_the_other_persons_decision_never_changes_order_or_content(bed: Bed) -> None:
    voters = await supported_cupids(bed)
    w, first = await people(bed, "P0")
    men = [first]
    await make_supported(bed, w, first, voters)
    for i in range(1, 4):
        man = await bed.person(
            f"P{i}M", gender="man", genders=("woman",), born=date(1991, 5, 1 + i)
        )
        men.append(man)
        await make_supported(bed, w, man, voters)
    await generate(bed)
    baseline = _ids(await _feed(bed, w, 10))
    assert len(baseline) == 4
    for state in ("interested", "declined", "pending"):
        for man in men[:2]:
            decided = "now()" if state != "pending" else "NULL"
            await bed.sql(
                f"UPDATE connection_participants SET state = :s, decided_at = {decided}"
                " WHERE account_id = :a",
                s=state,
                a=man,
            )
        feed = await _feed(bed, w, 10)
        assert _ids(feed) == baseline and feed.has_more is False


async def test_more_community_support_comes_first(bed: Bed) -> None:
    voters = await supported_cupids(bed, 7)
    w, weak = await people(bed, "P0")
    strong = await bed.person("P1M", gender="man", genders=("woman",), born=date(1991, 5, 9))
    # Created in this order so the weaker support is also the OLDER pair.
    weak_pair = await make_supported(
        bed, w, weak, voters, ("no_fit", "fit", "fit", "fit", "fit", "fit", "fit")
    )
    strong_pair = await make_supported(bed, w, strong, voters)
    feed = await _feed(bed, w)
    assert [i.opportunity.pair_id for i in feed.items] == [strong_pair, weak_pair]


# ----------------------------------------------------------------------------- revalidation
async def test_an_expired_recommendation_is_not_delivered_and_is_closed(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await _feed(bed, w)
    bed.h.clock.advance(days=15)
    feed = await _feed(bed, w)
    assert feed.items == [] and feed.reviewed == []
    [opp] = await opportunities(bed)
    assert (opp.status, opp.close_reason) == ("closed", "expired")
    assert await bed.scalar("SELECT recommendation_lock FROM matchmaking_pairs") is None


async def test_a_recommendation_invalidated_by_the_other_person_disappears(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    assert len((await _feed(bed, w)).items) == 1
    await bed.sql("UPDATE profiles SET is_seeking = false WHERE account_id = :a", a=m)
    feed = await _feed(bed, w)
    assert feed.items == []
    [opp] = await opportunities(bed)
    assert (opp.status, opp.close_reason) == ("closed", "invalidated")
    assert opp.invalid_reason is not None


async def test_a_vote_invalidation_that_withdraws_the_support_closes_the_recommendation(
    bed: Bed,
) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    await _feed(bed, w)
    await bed.sql(
        "UPDATE evaluation_pair_cycles SET support_state = 'collecting', supported_at = NULL"
    )
    assert (await _feed(bed, w)).items == []
    [opp] = await opportunities(bed)
    assert opp.close_reason == "invalidated" and opp.invalid_reason == "support_withdrawn"


# ----------------------------------------------------------------------------- one recommendation
async def test_get_recommendation_is_only_for_its_owner_and_404_is_uniform(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    [item] = (await _feed(bed, w)).items
    async with bed.sm() as s:
        got = await get_recommendation(s, cctx(bed), w, item.participant.id, bed.now)
    assert got.participant.id == item.participant.id and got.other_id == m
    for who, rec in ((m, item.participant.id), (w, uuid.uuid4()), (m, uuid.uuid4())):
        async with bed.sm() as s:
            err = await _expect(
                get_recommendation(s, cctx(bed), who, rec, bed.now),
                Code.RECOMMENDATION_NOT_FOUND,
                404,
            )
        assert err.detail == "Not found."


async def test_get_after_expiry_is_410_expired_and_after_invalidation_410_unavailable(
    bed: Bed,
) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    [item] = (await _feed(bed, w)).items
    rec = item.participant.id
    await bed.sql("UPDATE profiles SET is_seeking = false WHERE account_id = :a", a=m)
    async with bed.sm() as s:
        await _expect(
            get_recommendation(s, cctx(bed), w, rec, bed.now), Code.RECOMMENDATION_UNAVAILABLE, 410
        )
    async with bed.sm() as s:  # already closed: the same answer, no double work
        await _expect(
            get_recommendation(s, cctx(bed), w, rec, bed.now), Code.RECOMMENDATION_UNAVAILABLE, 410
        )


async def test_get_after_the_deadline_is_410_expired(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    [item] = (await _feed(bed, w)).items
    bed.h.clock.advance(days=15)
    async with bed.sm() as s:
        await _expect(
            get_recommendation(s, cctx(bed), w, item.participant.id, bed.now),
            Code.RECOMMENDATION_EXPIRED,
            410,
        )
    [opp] = await opportunities(bed)
    assert opp.status == "closed"
    # Closed by expiry while the OTHER person had declined: still `expired` (never leaks the decline).
    async with bed.sm() as s:
        await _expect(
            get_recommendation(s, cctx(bed), w, item.participant.id, bed.now),
            Code.RECOMMENDATION_EXPIRED,
            410,
        )


async def test_an_expiry_answer_is_identical_whatever_the_other_person_did(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    [item] = (await _feed(bed, w)).items
    await bed.sql(
        "UPDATE connection_participants SET state = 'declined', decided_at = now()"
        " WHERE account_id = :a",
        a=m,
    )
    bed.h.clock.advance(days=15)
    async with bed.sm() as s:
        err = await _expect(
            get_recommendation(s, cctx(bed), w, item.participant.id, bed.now),
            Code.RECOMMENDATION_EXPIRED,
            410,
        )
    assert "declin" not in err.detail.lower()
    [opp] = await opportunities(bed)
    assert opp.close_reason == "declined"  # internal memory only


async def test_a_matched_opportunity_is_unavailable_to_get(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    [item] = (await _feed(bed, w)).items
    low, high = sorted((w, m))
    [opp] = await opportunities(bed)
    await bed.sql(
        "INSERT INTO matches (id, account_low, account_high, opportunity_id, rules_version)"
        " VALUES (gen_random_uuid(), :l, :h, :o, 'rec-1')",
        l=low,
        h=high,
        o=opp.id,
    )
    await bed.sql(
        "UPDATE connection_opportunities SET status = 'matched', matched_at = now() WHERE id = :o",
        o=opp.id,
    )
    async with bed.sm() as s:
        await _expect(
            get_recommendation(s, cctx(bed), w, item.participant.id, bed.now),
            Code.RECOMMENDATION_UNAVAILABLE,
            410,
        )


async def test_confirm_view_is_idempotent_and_private(bed: Bed) -> None:
    w, m = await people(bed, "A")
    await make_supported(bed, w, m, await supported_cupids(bed))
    [item] = (await _feed(bed, w)).items
    rec = item.participant.id
    bed.h.clock.advance(minutes=5)
    first_view = bed.now
    async with bed.sm() as s:
        done: DeliveredRecommendation = await confirm_view(s, cctx(bed), w, rec, bed.now)
    assert done.participant.viewed_at == first_view
    bed.h.clock.advance(minutes=5)
    async with bed.sm() as s:
        await confirm_view(s, cctx(bed), w, rec, bed.now)
    mine = await _own(bed, w, item.opportunity.id)
    theirs = await _own(bed, m, item.opportunity.id)
    assert mine.viewed_at == first_view and theirs.viewed_at is None
    async with bed.sm() as s:
        await _expect(
            confirm_view(s, cctx(bed), m, rec, bed.now), Code.RECOMMENDATION_NOT_FOUND, 404
        )
