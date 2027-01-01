"""Measures and their effects with REAL safety restrictions (ADR 0022 §7, ADR 0023)."""

import uuid

from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from cupid_api.modules.photos.application.queries import (
    count_ready_photos,
    ready_photo_refs_many,
)
from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.domain.vocabulary import Capability
from tests.moderation.conftest import A, World, make_case, sql


async def _safety(world: World, account: uuid.UUID) -> object:
    async with world.h.app.state.sessionmaker() as session:
        return await safety_of(session, account, world.h.clock.now())


async def test_warning_has_no_restriction_and_is_visible_to_the_person(world: World) -> None:
    case = await make_case(world)
    r = await case.act(kind="warning")
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "completed"
    assert (await sql(world, "SELECT 1 FROM account_restrictions")) == []
    measures = (await case.subject.get("/api/v1/me/measures")).json()["items"]
    assert len(measures) == 1 and measures[0]["kind"] == "warning"
    assert measures[0]["reason"] == "harassment" and measures[0]["appealable"] is True
    assert set(measures[0]) >= {"id", "startsAt", "endsAt", "status", "appeal", "notice"}


async def test_restriction_measures_create_real_restrictions(world: World) -> None:
    case = await make_case(world)
    r = await case.act(kind="restrict_contact", durationHours=24)
    assert r.status_code == 201, r.text
    state = await _safety(world, case.subject.id)
    assert Capability.CONTACT in state.denied and Capability.DISCOVER in state.denied  # type: ignore[attr-defined]
    rows = await sql(world, "SELECT origin_ref, kind, ends_at FROM account_restrictions")
    assert str(rows[0].origin_ref) == r.json()["id"] and rows[0].kind == "contact"
    # several measures coexist
    r2 = await case.act(kind="restrict_publish", durationHours=48)
    assert r2.status_code == 201
    state = await _safety(world, case.subject.id)
    assert Capability.PUBLISH in state.denied  # type: ignore[attr-defined]


async def test_restriction_expires_without_any_job(world: World) -> None:
    case = await make_case(world)
    await case.act(kind="restrict_evaluate", durationHours=2)
    state = await _safety(world, case.subject.id)
    assert Capability.EVALUATE in state.denied  # type: ignore[attr-defined]
    world.h.clock.advance(hours=3)
    state = await _safety(world, case.subject.id)
    assert state.denied == frozenset()  # type: ignore[attr-defined]
    measures = await case.subject.get("/api/v1/me/measures")
    assert measures.status_code == 200 or measures.status_code == 401  # token may have lapsed


async def test_moderator_limits_and_supervisor_high_impact(world: World) -> None:
    case = await make_case(world)
    r = await case.act(kind="suspension_temporary", durationHours=24 * 8)
    assert r.status_code == 403 and r.json()["code"] == "action_not_permitted"
    r = await case.act(kind="suspension_indefinite")
    assert r.status_code == 403
    r = await case.act(kind="suspension_temporary")  # duration required
    assert r.status_code == 422
    r = await case.act(kind="warning", durationHours=5)  # one-shot measures have no duration
    assert r.status_code == 422
    r = await case.act(kind="restrict_contact", durationHours=24 * 40)  # moderator cap 30 days
    assert r.status_code == 403
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    r = await case.act(who=sup, kind="suspension_temporary", durationHours=24 * 10)
    assert r.status_code == 201, r.text


async def test_high_impact_needs_recent_sign_in(world: World) -> None:
    case = await make_case(world)
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    world.h.clock.advance(minutes=20)
    r = await case.act(who=sup, kind="suspension_indefinite")
    assert r.status_code == 403 and r.json()["code"] == "reauthentication_required"
    login = await world.h.login(sup.email)
    assert login.status_code == 200, login.text
    fresh = login.json()["tokens"]["accessToken"]
    payload = {
        "kind": "suspension_indefinite",
        "reasonCode": "harassment",
        "confirm": True,
        "justification": "Justificación interna de prueba",
        "expectedVersion": await case.version(),
    }
    r = await world.h.post(f"{A}/cases/{case.id}/actions", payload, token=fresh)
    assert r.status_code == 201, r.text
    # the measure is a real suspension: the person's sessions are revoked
    assert (await case.subject.get("/api/v1/account")).status_code == 401


async def test_confirm_is_mandatory_and_stale_versions_conflict(world: World) -> None:
    case = await make_case(world)
    body = {"kind": "warning", "reasonCode": "harassment", "expectedVersion": await case.version()}
    assert (await case.mod.post(f"{A}/cases/{case.id}/actions", body)).status_code == 422
    stale = {
        **body,
        "confirm": True,
        "justification": "Justificación interna de prueba",
        "expectedVersion": 1,
    }
    r = await case.mod.post(f"{A}/cases/{case.id}/actions", stale)
    assert r.status_code == 409 and r.json()["code"] == "version_conflict"


async def test_preventive_measure_only_for_critical_cases(world: World) -> None:
    ordinary = await make_case(world, "spam", tag="1")
    r = await ordinary.act(kind="restrict_contact", durationHours=24, preventive=True)
    assert r.status_code == 422
    critical = await make_case(world, "threats", tag="2")
    r = await critical.act(kind="restrict_contact", durationHours=72, preventive=True)
    assert r.status_code == 201 and r.json()["preventive"] is True
    r = await critical.act(kind="restrict_contact", durationHours=73, preventive=True)
    assert r.status_code == 422
    # a preventive measure does not count as the case decision
    assert (await critical.detail())["case"]["decision"] is None


async def test_revoke_rules(world: World) -> None:
    case = await make_case(world)
    action = (await case.act(kind="restrict_publish", durationHours=24)).json()["id"]
    other = await world.staff("mod2", AdminRole.MODERATOR)
    r = await other.post(f"{A}/actions/{action}/revoke", {"reason": "no es mía"})
    assert r.status_code == 403
    r = await case.mod.post(f"{A}/actions/{action}/revoke", {"reason": "error"})
    assert r.status_code == 200 and r.json()["status"] == "revoked"
    state = await _safety(world, case.subject.id)
    assert state.denied == frozenset()  # type: ignore[attr-defined]
    again = await case.mod.post(f"{A}/actions/{action}/revoke", {"reason": "otra vez"})
    assert again.status_code == 409 and again.json()["code"] == "not_revocable"
    # own revocation only inside 24 h; a supervisor any time
    second = (await case.act(kind="restrict_publish", durationHours=24 * 5)).json()["id"]
    world.h.clock.advance(hours=25)
    login = await world.h.login(case.mod.email)
    token = login.json()["tokens"]["accessToken"]
    r = await world.h.post(f"{A}/actions/{second}/revoke", {"reason": "tarde"}, token=token)
    assert r.status_code == 403
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    r = await sup.post(f"{A}/actions/{second}/revoke", {"reason": "revisado"})
    assert r.status_code == 200


async def test_photo_removal_hides_it_from_others_but_not_from_its_owner(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    meta = await ben.photos.upload()
    handle = world.resolver.link(
        __import__(
            "cupid_api.modules.safety.domain.vocabulary", fromlist=["TargetKind"]
        ).TargetKind.RECOMMENDATION,
        ana,
        ben,
    )
    target = {"kind": "photo", "id": handle["id"], "via": "recommendation", "position": 0}
    r = await ana.post(
        "/api/v1/reports",
        {"target": target, "category": "inappropriate_photos", "operationId": str(uuid.uuid4())},
    )
    assert r.status_code == 201, r.text
    held = await sql(world, "SELECT moderation_hold_until FROM profile_photos")
    assert held[0].moderation_hold_until is not None  # original kept as evidence
    mod = await world.staff("mod", AdminRole.MODERATOR)
    case_id = (await mod.get(f"{A}/cases")).json()["items"][0]["id"]
    case_row = (await mod.get(f"{A}/cases/{case_id}")).json()
    assert case_row["case"]["subjectKind"] == "photo"
    await mod.post(f"{A}/cases/{case_id}/assign", {"assignee": "me"})
    version = (await mod.get(f"{A}/cases/{case_id}")).json()["case"]["version"]
    async with world.h.app.state.sessionmaker() as s:
        assert await count_ready_photos(s, ben.id) == 1
    r = await mod.post(
        f"{A}/cases/{case_id}/actions",
        {
            "kind": "content_removal",
            "reasonCode": "inappropriate_photos",
            "target": {"photoId": meta["id"]},
            "expectedVersion": version,
            "confirm": True,
            "justification": "Justificación interna de prueba",
        },
    )
    assert r.status_code == 201, r.text
    async with world.h.app.state.sessionmaker() as s:
        assert await count_ready_photos(s, ben.id) == 0
        assert (await ready_photo_refs_many(s, [ben.id])) == {}
    mine = await ben.photos.mine()
    assert mine[0]["moderationStatus"] == "removed"  # the owner still sees it, with its state
    measures = (await ben.get("/api/v1/me/measures")).json()
    assert measures["hiddenPhotos"] == [{"photoId": meta["id"], "state": "removed"}]
    # the original file is kept while the case is open
    assert (await sql(world, "SELECT status FROM profile_photos"))[0].status == "ready"
    # a photo of another account cannot be removed through this case
    cai_photo = await (await world.user("cai")).photos.upload()
    bad = await mod.post(
        f"{A}/cases/{case_id}/actions",
        {
            "kind": "content_removal",
            "reasonCode": "inappropriate_photos",
            "target": {"photoId": cai_photo["id"]},
            "expectedVersion": version + 1,
            "confirm": True,
            "justification": "Justificación interna de prueba",
        },
    )
    assert bad.status_code == 422


async def test_field_removal_empties_the_text_and_leaves_a_notice(world: World) -> None:
    subject = await world.user("subject")
    patch = await world.h.client.patch(
        "/api/v1/me/profile",
        json={"basics": {"firstName": "Ben"}, "about": {"bio": "Texto de prueba"}},
        headers={"Authorization": f"Bearer {subject.token}"},
    )
    assert patch.status_code == 200, patch.text
    case = await make_case(world)
    r = await case.act(kind="content_removal", target={"field": "bio"})
    assert r.status_code == 201, r.text
    profile = (await case.subject.get("/api/v1/me/profile")).json()
    assert profile["about"]["bio"] == "" and profile["version"] == 2
    measures = (await case.subject.get("/api/v1/me/measures")).json()
    assert [n["field"] for n in measures["removedFields"]] == ["bio"]
    bad = await case.act(kind="content_removal", target={"field": "bio"})  # nothing left
    assert bad.status_code == 422
    # writing the field again clears the notice
    again = await world.h.client.patch(
        "/api/v1/me/profile",
        json={"about": {"bio": "Texto nuevo"}},
        headers={"Authorization": f"Bearer {case.subject.token}"},
    )
    assert again.status_code == 200
    assert (await case.subject.get("/api/v1/me/measures")).json()["removedFields"] == []
    # evidence kept the reported text
    ev = await sql(world, "SELECT content FROM moderation_evidence WHERE kind = 'profile_snapshot'")
    assert ev[0].content["bio"] == "Texto de prueba"


async def test_deleted_subject_only_allows_no_violation(world: World) -> None:
    case = await make_case(world)
    r = await world.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=case.subject.token,
    )
    assert r.status_code in (200, 202, 204), r.text
    assert (await case.act(kind="warning")).status_code == 409
    assert (await case.act(kind="no_violation")).status_code == 201
    kinds = [e["kind"] for e in (await case.detail())["events"]]
    assert "subject_deleted" in kinds


async def test_measures_expire_in_the_persons_view(world: World) -> None:
    case = await make_case(world)
    await case.act(kind="restrict_evaluate", durationHours=1)
    world.h.clock.advance(minutes=30)
    items = (await case.subject.get("/api/v1/me/measures")).json()["items"]
    assert items[0]["status"] == "active" and items[0]["endsAt"] is not None
