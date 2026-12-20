"""Phase 8 review — bypassing a block or a measure: direct routes, undo/recover, URLs signed
earlier, a second acceptance racing a block, a vote racing a suspension."""

import asyncio
from datetime import date
from typing import Any

import pytest

from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.matchmaking.helpers import Bed, write_photo_files
from tests.safety.helpers import lift, restrict
from tests.security.phase7.helpers import couple, decide, matches
from tests.security.phase8.helpers import block, op, trio

pytestmark = pytest.mark.db


async def _rec_url(who: Any, rec: str) -> str:
    r = await who.get(f"/recommendations/{rec}")
    assert r.status_code == 200, r.text
    url: str = r.json()["person"]["photos"][0]["urls"]["full"]
    return url


async def test_every_route_of_a_blocked_pair_is_closed_and_no_match_appears(bed: Bed) -> None:
    t = await trio(bed)
    assert (await decide(t.ana, t.rec_ana)).status_code == 201  # Ana said «Me interesa»
    assert (await block(t.ben, t.rec_ben)).status_code == 201
    attempts: dict[str, Any] = {
        "decide": lambda: decide(t.ana, t.rec_ana, "interested"),
        "decide-ben": lambda: decide(t.ben, t.rec_ben, "interested"),
        "undo": lambda: t.ana.post(f"/recommendations/{t.rec_ana}/undo", {"operationId": op()}),
        "recover": lambda: t.ana.post(
            f"/recommendations/{t.rec_ana}/recover", {"operationId": op()}
        ),
        "withdraw": lambda: t.ana.post(
            f"/recommendations/{t.rec_ana}/withdraw", {"operationId": op()}
        ),
        "recover-ben": lambda: t.ben.post(
            f"/recommendations/{t.rec_ben}/recover", {"operationId": op()}
        ),
    }
    for label, call in attempts.items():
        r = await call()
        assert r.status_code in (403, 404, 409, 410), (label, r.status_code, r.text)
    assert await matches(bed) == []
    # and the same «second acceptance» sent twice more, now with fresh operation ids
    for _ in range(2):
        assert (await decide(t.ana, t.rec_ana)).status_code in (403, 404, 409, 410)
        assert (await decide(t.ben, t.rec_ben)).status_code in (403, 404, 409, 410)
    assert await matches(bed) == []


async def test_unblocking_never_revives_an_opportunity_or_a_match(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    block_id = (await block(t.ben, t.rec_ben)).json()["id"]
    r = await bed.h.client.delete(f"/api/v1/safety/blocks/{block_id}", headers=t.ben.headers())
    assert r.status_code == 204
    for who, rec in ((t.ana, t.rec_ana), (t.ben, t.rec_ben)):
        assert (await decide(who, rec)).status_code in (403, 404, 409, 410)
        recover = await who.post(f"/recommendations/{rec}/recover", {"operationId": op()})
        assert recover.status_code in (403, 404, 409, 410)
    assert await matches(bed) == []


async def test_a_signed_url_dies_with_block_suspension_and_comes_back_only_by_policy(
    bed: Bed,
) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    url = await _rec_url(t.ana, t.rec_ana)
    assert (await bed.h.client.get(url)).status_code == 200
    rid = await restrict(bed, t.ben.id, RestrictionKind.SUSPENSION)
    assert (await bed.h.client.get(url)).status_code == 404  # suspended person's photo
    assert await lift(bed, rid)
    assert (await bed.h.client.get(url)).status_code == 200
    await block(t.ana, t.rec_ana)
    assert (await bed.h.client.get(url)).status_code == 404  # blocked: the old URL is dead


async def test_a_removed_photo_stops_serving_through_every_signed_url(bed: Bed) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    url = await _rec_url(t.ana, t.rec_ana)
    assert (await bed.h.client.get(url)).status_code == 200
    await bed.sql(
        "UPDATE profile_photos SET moderation_status = 'removed' WHERE account_id = :a", a=t.ben.id
    )
    assert (await bed.h.client.get(url)).status_code == 404
    own = await t.ben.get("/me/photos")
    assert own.status_code == 200  # the owner still sees their own photo list


async def test_signed_assignment_photo_dies_when_the_cupid_blocks_a_member(bed: Bed) -> None:
    from tests.evaluations.helpers import one_pair

    await one_pair(bed)
    await write_photo_files(bed)
    cupid_user = await bed.api_user("cupido@example.com", "Cupido")
    item = (await cupid_user.request(1)).json()["items"][0]
    url = item["first"]["photos"][0]["urls"]["full"]
    assert (await bed.h.client.get(url)).status_code == 200
    r = await cupid_user.post(
        "/safety/blocks",
        {
            "target": {"kind": "assignment_member", "id": item["id"], "side": "b"},
            "operationId": op(),
        },
    )
    assert r.status_code == 201, r.text
    assert (await bed.h.client.get(url)).status_code == 404  # whole pair is gone for this Cupid


@pytest.mark.parametrize("round_", [0, 1, 2])
async def test_block_racing_the_second_acceptance_over_http_never_leaves_a_live_match(
    bed: Bed, round_: int
) -> None:
    ana, ben, opp = await couple(
        bed, round_, (["Clara", "Dora", "Elena"][round_], ["Bruno", "Carlos", "Damian"][round_])
    )
    assert (await decide(ana, str(opp.rec[ana.id]))).status_code == 201
    results = await asyncio.gather(
        decide(ben, str(opp.rec[ben.id])),
        block(ana, str(opp.rec[ana.id])),
        return_exceptions=True,
    )
    blocked = results[1]
    assert not isinstance(blocked, BaseException), blocked
    assert blocked.status_code == 201
    live = [m for m in await matches(bed) if m.status == "active"]
    assert live == []
    active_blocks = await bed.scalar("SELECT count(*) FROM user_blocks WHERE status = 'active'")
    assert active_blocks == 1
    # whichever won, the opportunity cannot be revived by anybody
    assert (await decide(ben, str(opp.rec[ben.id]))).status_code in (403, 404, 409, 410)


async def test_vote_racing_a_suspension_never_counts_after_the_suspension(bed: Bed) -> None:
    from tests.evaluations.helpers import one_pair

    await one_pair(bed)
    cupid_user = await bed.api_user("cupido@example.com", "Cupido")
    item = (await cupid_user.request(1)).json()["items"][0]

    async def _vote() -> Any:
        return await cupid_user.post(
            f"/cupid/assignments/{item['id']}/evaluation",
            {"decision": "fit", "operationId": op()},
        )

    results = await asyncio.gather(
        _vote(), restrict(bed, cupid_user.id, RestrictionKind.SUSPENSION), return_exceptions=True
    )
    assert not isinstance(results[1], Exception), results[1]
    rows = await bed.sql("SELECT status FROM evaluations")
    assert len(rows) <= 1
    # after the suspension committed, no vote of this person is possible, on any assignment
    again = await cupid_user.post(
        f"/cupid/assignments/{item['id']}/evaluation", {"decision": "no_fit", "operationId": op()}
    )
    assert again.status_code in (401, 403, 404, 409, 410)
    assert again.status_code != 201
    assert await bed.scalar("SELECT count(*) FROM evaluations") == len(rows)
    # the suspended person cannot ask for new pairs either
    assert (await cupid_user.post("/cupid/assignments", {"want": 2})).status_code in (401, 403)


async def test_a_vote_under_an_evaluate_restriction_is_refused_but_decisions_still_work(
    bed: Bed,
) -> None:
    t = await trio(bed)
    await restrict(bed, t.ana.id, RestrictionKind.EVALUATE)
    assert (await decide(t.ana, t.rec_ana)).status_code == 201  # EVALUATE ≠ CONTACT
    assert (await t.ana.post("/cupid/assignments", {"want": 1})).status_code == 403


_ = date


async def test_a_suspended_person_is_cut_from_the_product_but_keeps_the_safety_routes(
    bed: Bed,
) -> None:
    t = await trio(bed)
    await restrict(bed, t.ana.id, RestrictionKind.SUSPENSION)
    login = await bed.h.login(t.ana.email)  # signing in is still possible (to read/appeal)
    assert login.status_code == 200
    token = login.json()["tokens"]["accessToken"]
    h = {"Authorization": f"Bearer {token}"}
    for path in ("/recommendations", "/matches", "/cupid/assignments", "/me/photos"):
        r = await bed.h.client.get(f"/api/v1{path}", headers=h)
        assert r.status_code == 403 and r.json()["code"] == "account_suspended", path
    for path in ("/safety/status", "/safety/blocks", "/me/measures", "/reports"):
        assert (await bed.h.client.get(f"/api/v1{path}", headers=h)).status_code == 200, path
    # their pending recommendation is never delivered to the other person
    assert (await t.ben.get(f"/recommendations/{t.rec_ben}")).status_code in (404, 410)
    assert (await t.ben.get("/recommendations")).json()["items"] == []


# Regression D-05 (fixed in Phase 8 integration).
async def test_a_replayed_decision_never_reports_a_safety_ended_match_as_active(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    match_id = (await decide(t.ben, t.rec_ben)).json()["matchId"]
    assert (await block(t.ben, match_id, kind="match")).status_code == 201
    assert await bed.scalar("SELECT status FROM matches") == "ended"
    for who, rec in ((t.ana, t.rec_ana), (t.ben, t.rec_ben)):
        r = await decide(who, rec)
        assert r.status_code in (403, 404, 409, 410) or r.json().get("matchStatus") != "active", (
            r.text
        )
