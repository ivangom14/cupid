"""Appeals (ADR 0022 §8): one per measure, idempotent, a different reviewer, no suspension."""

import uuid
from typing import Any

from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from cupid_api.modules.safety.application.policy import safety_of
from tests.moderation.conftest import A, Case, World, make_case, sql

M = "/api/v1/me/measures"


async def _measure(case: Case, **body: Any) -> str:
    r = await case.act(**body)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def test_appeal_is_idempotent_and_unique(world: World) -> None:
    case = await make_case(world)
    action = await _measure(case, kind="warning")
    op = uuid.uuid4()
    body = {"statement": "No fui yo.", "operationId": str(op)}
    first = await case.subject.post(f"{M}/{action}/appeal", body)
    assert first.status_code == 201, first.text
    replay = await case.subject.post(f"{M}/{action}/appeal", body)
    assert replay.status_code == 200 and replay.json()["id"] == first.json()["id"]
    other = await case.subject.post(f"{M}/{action}/appeal", {"operationId": str(uuid.uuid4())})
    assert other.status_code == 409 and other.json()["code"] == "appeal_exists"
    view = (await case.subject.get(M)).json()["items"][0]
    assert view["appealable"] is False and view["appeal"]["status"] == "pending"
    assert (await sql(world, "SELECT count(*) AS n FROM moderation_appeals"))[0].n == 1


async def test_only_the_owner_can_appeal_real_measures(world: World) -> None:
    case = await make_case(world)
    action = await _measure(case, kind="warning")
    stranger = await world.user("stranger")
    r = await stranger.post(f"{M}/{action}/appeal", {"operationId": str(uuid.uuid4())})
    assert r.status_code == 404
    r = await case.subject.post(f"{M}/{uuid.uuid4()}/appeal", {"operationId": str(uuid.uuid4())})
    assert r.status_code == 404
    decision = await _measure(case, kind="no_violation")  # not a measure for the person
    r = await case.subject.post(f"{M}/{decision}/appeal", {"operationId": str(uuid.uuid4())})
    assert r.status_code == 404
    r = await case.subject.post(
        f"{M}/{action}/appeal", {"statement": "x" * 1001, "operationId": str(uuid.uuid4())}
    )
    assert r.status_code == 422


async def test_appealing_does_not_suspend_the_measure(world: World) -> None:
    case = await make_case(world)
    action = await _measure(case, kind="restrict_contact", durationHours=48)
    r = await case.subject.post(f"{M}/{action}/appeal", {"operationId": str(uuid.uuid4())})
    assert r.status_code == 201
    async with world.h.app.state.sessionmaker() as s:
        assert (await safety_of(s, case.subject.id, world.h.clock.now())).denied


async def test_ended_measures_answer_410(world: World) -> None:
    case = await make_case(world)
    action = await _measure(case, kind="restrict_publish", durationHours=1)
    revoked = await _measure(case, kind="restrict_evaluate", durationHours=5)
    assert (
        await case.mod.post(f"{A}/actions/{revoked}/revoke", {"reason": "error"})
    ).status_code == 200
    world.h.clock.advance(minutes=90)
    login = await world.h.login(case.subject.email)
    token = login.json()["tokens"]["accessToken"]
    for measure in (action, revoked):
        r = await world.h.post(
            f"{M}/{measure}/appeal", {"operationId": str(uuid.uuid4())}, token=token
        )
        assert r.status_code == 410 and r.json()["code"] == "measure_not_applicable"


async def test_upheld_appeal_revokes_the_measure(world: World) -> None:
    case = await make_case(world)
    action = await _measure(case, kind="restrict_contact", durationHours=72)
    appeal = (
        await case.subject.post(f"{M}/{action}/appeal", {"operationId": str(uuid.uuid4())})
    ).json()["id"]
    # moderators cannot review appeals
    assert (await case.mod.get(f"{A}/appeals")).status_code == 403
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    listed = (await sup.get(f"{A}/appeals")).json()["items"]
    assert [a["id"] for a in listed] == [appeal] and listed[0]["measureKind"] == "restrict_contact"
    assert (await sup.get(f"{A}/appeals/{appeal}")).status_code == 200
    r = await sup.post(f"{A}/appeals/{appeal}/resolve", {"outcome": "upheld", "note": "interna"})
    assert r.status_code == 200 and r.json()["status"] == "upheld"
    async with world.h.app.state.sessionmaker() as s:
        assert not (await safety_of(s, case.subject.id, world.h.clock.now())).denied
    view = (await case.subject.get(M)).json()["items"][0]
    assert view["status"] == "revoked" and view["appeal"]["outcome"] == "upheld"
    assert "interna" not in str(view)  # the internal note never reaches the person
    again = await sup.post(f"{A}/appeals/{appeal}/resolve", {"outcome": "rejected"})
    assert again.status_code == 409 and again.json()["code"] == "appeal_resolved"


async def test_rejected_appeal_keeps_the_measure(world: World) -> None:
    case = await make_case(world)
    action = await _measure(case, kind="restrict_contact", durationHours=72)
    appeal = (
        await case.subject.post(f"{M}/{action}/appeal", {"operationId": str(uuid.uuid4())})
    ).json()["id"]
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    r = await sup.post(f"{A}/appeals/{appeal}/resolve", {"outcome": "rejected"})
    assert r.status_code == 200
    async with world.h.app.state.sessionmaker() as s:
        assert (await safety_of(s, case.subject.id, world.h.clock.now())).denied
    assert (await case.subject.get(M)).json()["items"][0]["appeal"]["outcome"] == "rejected"


async def test_reviewer_must_differ_unless_alone(world: World) -> None:
    case = await make_case(world, tag="x")
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    action = (await case.act(who=sup, kind="restrict_contact", durationHours=24 * 10)).json()["id"]
    appeal = (
        await case.subject.post(f"{M}/{action}/appeal", {"operationId": str(uuid.uuid4())})
    ).json()["id"]
    sup2 = await world.staff("sup2", AdminRole.SUPERVISOR)
    r = await sup.post(f"{A}/appeals/{appeal}/resolve", {"outcome": "upheld"})
    assert r.status_code == 403 and r.json()["code"] == "reviewer_conflict"
    assert (
        await sup2.post(f"{A}/appeals/{appeal}/resolve", {"outcome": "rejected"})
    ).status_code == 200
    # a lone supervisor may review their own measure; the audit marks it
    await world.revoke(sup2, AdminRole.SUPERVISOR)
    other = await make_case(world, tag="y")
    r2 = await other.act(who=sup, kind="restrict_contact", durationHours=24 * 10)
    assert r2.status_code == 201, r2.text
    act2 = r2.json()["id"]
    ap2 = await other.subject.post(f"{M}/{act2}/appeal", {"operationId": str(uuid.uuid4())})
    assert ap2.status_code == 201, ap2.text
    appeal2 = ap2.json()["id"]
    assert (
        await sup.post(f"{A}/appeals/{appeal2}/resolve", {"outcome": "rejected"})
    ).status_code == 200
    rows = await sql(
        world, "SELECT after FROM moderation_audit_log WHERE action = 'appeal.resolved'"
    )
    assert any(r.after.get("same_reviewer") for r in rows)


async def test_pending_appeals_close_when_the_person_deletes_the_account(world: World) -> None:
    case = await make_case(world)
    action = await _measure(case, kind="warning")
    await case.subject.post(f"{M}/{action}/appeal", {"operationId": str(uuid.uuid4())})
    r = await world.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=case.subject.token,
    )
    assert r.status_code in (200, 202, 204), r.text
    rows = await sql(world, "SELECT status, resolution_code FROM moderation_appeals")
    assert (rows[0].status, rows[0].resolution_code) == ("closed", "subject_deleted")
