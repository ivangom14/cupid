"""The wire contract: `quip` on the assignment, `GET …/quip`, authorisation and voting."""

import asyncio
import uuid

import pytest

from cupid_api.core.llm import LlmErrorCode
from tests.matchmaking.helpers import Bed
from tests.matchmaking.quips.helpers import TEXT, cupid_with_item, make_people, quip_rows, use

pytestmark = pytest.mark.db


async def test_assignment_carries_the_quip_only_once_generated(bed: Bed) -> None:
    await make_people(bed)
    fake = use(bed)
    cupid, assignment = await cupid_with_item(bed)
    body = (await cupid.get(f"/cupid/assignments/{assignment}")).json()
    assert body["quip"] is None and "sparks" not in body
    assert {"lifestyle", "traits", "prompts"}.isdisjoint(body["first"])
    assert fake.calls == 0  # reading assignments never generates

    r = await cupid.get(f"/cupid/assignments/{assignment}/quip")
    assert r.status_code == 200, r.text
    assert r.json() == {"text": TEXT, "source": "generated", "retryAfterSeconds": None}
    for path in ("/cupid/assignments", f"/cupid/assignments/{assignment}"):
        payload = (await cupid.get(path)).json()
        item = payload["items"][0] if "items" in payload else payload
        assert item["quip"] == r.json()
    assert fake.calls == 1


async def test_stale_quip_is_not_listed_after_a_profile_change(bed: Bed) -> None:
    pair = await make_people(bed)
    use(bed)
    cupid, assignment = await cupid_with_item(bed)
    await cupid.get(f"/cupid/assignments/{assignment}/quip")
    await bed.sql("UPDATE profiles SET bio = 'Otra.' WHERE account_id = :a", a=pair.a)
    assert (await cupid.get(f"/cupid/assignments/{assignment}")).json()["quip"] is None


async def test_two_cupids_share_one_generation(bed: Bed) -> None:
    await make_people(bed)
    fake = use(bed, delay=0.2)
    one, first = await cupid_with_item(bed, "uno@example.com")
    two, second = await cupid_with_item(bed, "dos@example.com")
    responses = await asyncio.gather(
        one.get(f"/cupid/assignments/{first}/quip"),
        two.get(f"/cupid/assignments/{second}/quip"),
    )
    assert [r.status_code for r in responses] == [200, 200]
    assert fake.calls == 1 and len(await quip_rows(bed)) == 1
    later = [
        (await one.get(f"/cupid/assignments/{first}/quip")).json(),
        (await two.get(f"/cupid/assignments/{second}/quip")).json(),
    ]
    assert later[0] == later[1] and later[0]["text"] == TEXT and fake.calls == 1


async def test_failing_quip_never_blocks_the_evaluation(bed: Bed) -> None:
    await make_people(bed)
    use(bed, LlmErrorCode.UNAVAILABLE)
    cupid, assignment = await cupid_with_item(bed)
    r = await cupid.get(f"/cupid/assignments/{assignment}/quip")
    assert r.status_code == 200
    assert r.json()["source"] == "fallback" and r.json()["retryAfterSeconds"] == 30
    vote = await cupid.post(
        f"/cupid/assignments/{assignment}/evaluation",
        {"decision": "fit", "operationId": str(uuid.uuid4())},
    )
    assert vote.status_code == 201, vote.text
    # Once voted the assignment is closed: no more quips for it.
    closed = await cupid.get(f"/cupid/assignments/{assignment}/quip")
    assert closed.status_code == 404


async def test_disabled_by_default_serves_a_fallback(bed: Bed) -> None:
    await make_people(bed)
    cupid, assignment = await cupid_with_item(bed)
    body = (await cupid.get(f"/cupid/assignments/{assignment}/quip")).json()
    assert body["source"] == "fallback" and body["text"] and body["retryAfterSeconds"] is None


async def test_quip_is_authorised_like_the_assignment(bed: Bed) -> None:
    await make_people(bed)
    fake = use(bed)
    _owner, assignment = await cupid_with_item(bed, "uno@example.com")
    other = await bed.api_user("dos@example.com")
    anonymous = await bed.h.client.get(f"/api/v1/cupid/assignments/{assignment}/quip")
    assert anonymous.status_code == 401
    for path in (assignment, str(uuid.uuid4())):
        r = await other.get(f"/cupid/assignments/{path}/quip")
        assert r.status_code == 404 and r.json()["code"] == "assignment_not_found"
        assert r.headers["content-type"].startswith("application/problem+json")
    assert fake.calls == 0


async def test_unavailable_pair_is_gone_and_nothing_is_sent(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed)
    cupid, assignment = await cupid_with_item(bed)
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=pair.a)
    r = await cupid.get(f"/cupid/assignments/{assignment}/quip")
    assert r.status_code == 410 and r.json()["code"] == "assignment_unavailable"
    assert fake.calls == 0


async def test_quip_route_is_rate_limited(make_bed: object) -> None:
    bed: Bed = make_bed(rate_limit_enabled=True, quip_endpoint_rate_per_minute=2)  # type: ignore[operator]
    await make_people(bed)
    cupid, assignment = await cupid_with_item(bed)
    path = f"/cupid/assignments/{assignment}/quip"
    assert [(await cupid.get(path)).status_code for _ in range(2)] == [200, 200]
    limited = await cupid.get(path)
    assert limited.status_code == 429 and limited.json()["retryAfterSeconds"] > 0
