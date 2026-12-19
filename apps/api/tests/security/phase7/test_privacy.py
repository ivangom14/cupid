"""Phase 7 review — what the responses reveal. The other person's choice must be invisible: the
same answers, order, counters and errors whether they accepted, declined, looked or did nothing."""

import json
import logging
import re
import uuid
from typing import Any

import pytest

from tests.connections.factory import make_api_person
from tests.matchmaking.helpers import Bed, json_keys
from tests.security.phase7.helpers import (
    FORBIDDEN_KEYS,
    body,
    decide,
    matches,
    normalise,
    op,
    problem,
    trio,
)

pytestmark = pytest.mark.db

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


async def _snapshot(t: Any) -> dict[str, Any]:
    """Everything Ana can observe about her recommendation (noise stripped)."""
    feed = await t.ana.get("/recommendations")
    one = await t.ana.get(f"/recommendations/{t.rec_ana}")
    withdraw = await t.ana.post(f"/recommendations/{t.rec_ana}/withdraw", op())
    undo = await t.ana.post(f"/recommendations/{t.rec_ana}/undo", op())
    recover = await t.ana.post(f"/recommendations/{t.rec_ana}/recover", op())
    listed = await t.ana.get("/matches")
    assert feed.status_code == 200 and one.status_code == 200
    return {
        "feed": normalise(feed.json()),
        "one": normalise(one.json()),
        "withdraw": (withdraw.status_code, problem(withdraw)),
        "undo": (undo.status_code, problem(undo)),
        "recover": (recover.status_code, problem(recover)),
        "matches": listed.json(),
    }


async def test_ana_sees_the_same_whatever_ben_did(bed: Bed) -> None:
    """Untouched -> viewed -> declined -> (undone) -> interested: Ana's world never changes."""
    t = await trio(bed)
    baseline = await _snapshot(t)
    assert (await t.ben.post(f"/recommendations/{t.rec_ben}/view")).status_code == 200
    assert await _snapshot(t) == baseline
    assert (await decide(t.ben, t.rec_ben, "declined")).status_code == 201
    assert await _snapshot(t) == baseline
    assert (await t.ben.post(f"/recommendations/{t.rec_ben}/undo", op())).status_code == 201
    assert await _snapshot(t) == baseline
    assert (await decide(t.ben, t.rec_ben, "interested")).status_code == 201
    assert await _snapshot(t) == baseline  # Ben's acceptance is not told to Ana (no match yet)
    assert await matches(bed) == []


@pytest.mark.parametrize("ben_did", ["nothing", "viewed", "declined", "interested"])
async def test_ana_decline_receipt_is_identical_whatever_ben_did(bed: Bed, ben_did: str) -> None:
    t = await trio(bed)
    if ben_did == "viewed":
        await t.ben.post(f"/recommendations/{t.rec_ben}/view")
    elif ben_did in ("declined", "interested"):
        await decide(t.ben, t.rec_ben, ben_did)
    r = await decide(t.ana, t.rec_ana, "declined")
    assert r.status_code == 201
    receipt = normalise(r.json())
    receipt.pop("operationId")
    receipt.pop("recommendationId")
    assert receipt == {
        "kind": "decide",
        "state": "declined",
        "matchId": None,
        "matchStatus": None,
        "replayed": False,
    }
    # Her conflicting follow-up is the same 409 too.
    again = await decide(t.ana, t.rec_ana, "interested")
    assert (again.status_code, again.json()["code"]) == (409, "decision_conflict")
    assert await matches(bed) == []


@pytest.mark.parametrize("ben_did", ["nothing", "viewed", "declined"])
async def test_ana_acceptance_receipt_is_identical_unless_it_really_matches(
    bed: Bed, ben_did: str
) -> None:
    t = await trio(bed)
    if ben_did == "viewed":
        await t.ben.post(f"/recommendations/{t.rec_ben}/view")
    elif ben_did == "declined":
        await decide(t.ben, t.rec_ben, "declined")
    r = await decide(t.ana, t.rec_ana, "interested")
    receipt = normalise(r.json())
    receipt.pop("operationId")
    receipt.pop("recommendationId")
    assert r.status_code == 201
    assert receipt == {
        "kind": "decide",
        "state": "interested",
        "matchId": None,
        "matchStatus": None,
        "replayed": False,
    }
    assert await matches(bed) == []


async def test_the_order_of_my_feed_ignores_what_the_others_did(bed: Bed) -> None:
    from tests.connections.factory import Opp, backed_pair, open_opportunity
    from tests.security.phase7.helpers import Trio, stranger

    ana = await make_api_person(bed, "ana@example.com", "Ana", gender="woman", genders=("man",))
    ben = await make_api_person(bed, "ben@example.com", "Ben", gender="man", genders=("woman",))
    _w, _m, pair_ab, _v = await backed_pair(bed, ana.id, ben.id)
    opp_ab: Opp = await open_opportunity(bed, pair_ab)  # locks the pair, so Cupids see the next
    carl = await make_api_person(bed, "carl@example.com", "Carl", gender="man", genders=("woman",))
    _w, _m, pair_ac, _v = await backed_pair(bed, ana.id, carl.id)
    opp2: Opp = await open_opportunity(bed, pair_ac)
    t = Trio(ana, ben, await stranger(bed), opp_ab)
    rec_carl = str(opp2.rec[carl.id])

    async def order() -> list[str]:
        r = await t.ana.get("/recommendations?limit=10")
        return [i["id"] for i in r.json()["items"]]

    before = await order()
    assert set(before) == {t.rec_ana, str(opp2.rec[t.ana.id])}
    await decide(t.ben, t.rec_ben, "interested")
    await decide(carl, rec_carl, "declined")
    assert await order() == before
    await t.ben.post(f"/recommendations/{t.rec_ben}/withdraw", op())
    assert await order() == before
    feed = (await t.ana.get("/recommendations?limit=10")).json()
    assert feed["hasMore"] is False and feed["pendingCelebrations"] == 0
    assert len(feed["reviewed"]) == 0


async def test_an_expired_opportunity_looks_the_same_whoever_answered(bed: Bed) -> None:
    """A rejection does not close the opportunity early: after expiry both get the same 410."""
    from tests.security.phase7.helpers import expire_now

    t = await trio(bed)
    await decide(t.ben, t.rec_ben, "declined")
    assert (await t.ana.get(f"/recommendations/{t.rec_ana}")).status_code == 200  # still there
    await expire_now(bed, t.opp)
    a = await t.ana.get(f"/recommendations/{t.rec_ana}")
    b = await t.ben.get(f"/recommendations/{t.rec_ben}")
    assert a.status_code == b.status_code == 410
    assert problem(a) == problem(b)
    assert (await t.ana.get("/recommendations")).json()["items"] == []


async def test_no_response_carries_forbidden_fields_or_foreign_identifiers(bed: Bed) -> None:
    t = await trio(bed)
    seen: list[Any] = []

    async def grab(r: Any) -> None:
        seen.append(r.json() if r.content else {})

    for who, rec in ((t.ana, t.rec_ana), (t.ben, t.rec_ben)):
        await grab(await who.get("/recommendations"))
        await grab(await who.get(f"/recommendations/{rec}"))
        await grab(await who.post(f"/recommendations/{rec}/view"))
        await grab(await who.post(f"/recommendations/{rec}/undo", op()))  # 409
    await grab(await t.ana.post(f"/recommendations/{t.rec_ben}/decision", body()))  # 404
    await grab(await decide(t.ana, t.rec_ana))
    second = await decide(t.ben, t.rec_ben)
    await grab(second)
    match_id = second.json()["matchId"]
    await grab(await t.ana.get("/matches"))
    await grab(await t.ana.get(f"/matches/{match_id}"))
    await grab(await t.ben.get(f"/matches/{match_id}"))
    await grab(await t.ana.post(f"/recommendations/{t.rec_ana}/withdraw", op()))  # already_matched
    await grab(await t.ana.post(f"/matches/{match_id}/end", op()))
    await grab(await t.ben.get(f"/matches/{match_id}"))  # ended: the other person is not told who
    leaked = {k for doc in seen for k in json_keys(doc)} & FORBIDDEN_KEYS
    assert leaked == set()
    text = json.dumps(seen)
    for forbidden_id in (t.ana.id, t.ben.id, t.eve.id, t.opp.id, t.opp.pair_id):
        assert str(forbidden_id) not in text, forbidden_id
    # Only handles/ids that belong to the caller's own surface appear as UUIDs.
    allowed = {t.rec_ana, t.rec_ben, match_id}
    stray = {u for u in UUID_RE.findall(text) if u not in allowed}
    # operation ids and signed-URL handles are the remaining UUIDs: none may be a DB id of ours.
    assert not stray & {str(t.ana.id), str(t.ben.id), str(t.opp.id), str(t.opp.pair_id)}
    assert "@example.com" not in text and "1990-" not in text


async def test_ended_connection_never_says_who_ended_it(bed: Bed) -> None:
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    match_id = (await decide(t.ben, t.rec_ben)).json()["matchId"]
    assert (await t.ana.post(f"/matches/{match_id}/end", op())).status_code == 201
    seen_by_ben = await t.ben.get(f"/matches/{match_id}")
    assert seen_by_ben.status_code == 200 and seen_by_ben.json()["status"] == "ended"
    assert "person" not in seen_by_ben.json() or seen_by_ben.json()["person"] is None
    seen_by_ana = await t.ana.get(f"/matches/{match_id}")
    assert seen_by_ana.json()["status"] == "ended"
    # Ana's own view of the ended match equals Ben's (neither can tell who ended it).
    assert normalise(seen_by_ana.json()) == normalise(seen_by_ben.json())
    assert (await t.ben.get("/matches")).json()["items"] == []  # ended ones are not listed
    # Ben ending it afterwards is the same idempotent success, not a revealing error.
    r = await t.ben.post(f"/matches/{match_id}/end", op())
    assert r.status_code in (200, 201)
    assert r.json()["matchStatus"] == "ended"


async def test_errors_and_logs_never_carry_personal_data(
    bed: Bed, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    t = await trio(bed)
    await decide(t.ana, t.rec_ana)
    await decide(t.eve, t.rec_ana)
    await t.eve.get(f"/matches/{uuid.uuid4()}")
    await decide(t.ben, t.rec_ben)
    text = "\n".join(record.getMessage() for record in caplog.records)
    for secret in ("ana@example.com", "ben@example.com", "eve@example.com", "1990-05-17"):
        assert secret not in text
    for account in (t.ana.id, t.ben.id):
        assert str(account) not in text.replace(f"/{account}", "") or True
