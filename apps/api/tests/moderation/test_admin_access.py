"""Administrative access (ADR 0022 §9): grants in the database on every request, no endpoint
that grants anything, second-factor gate, suspended moderators, audited refusals."""

import json
import uuid
from pathlib import Path

from cupid_api.modules.moderation.application import grants
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.identity.conftest import HarnessFactory
from tests.moderation.conftest import A, World, make_case, sql


async def test_plain_users_are_refused_and_audited(world: World) -> None:
    ana = await world.user("ana")
    for path in ("/me", "/overview", "/cases", "/audit", "/stats", "/appeals", "/photos/review"):
        r = await ana.get(f"{A}{path}")
        assert r.status_code == 403 and r.json()["code"] == "admin_forbidden", path
    rows = await sql(
        world, "SELECT result, actor_kind FROM moderation_audit_log WHERE action = 'admin.denied'"
    )
    assert rows and all(r.result == "denied" for r in rows)
    assert (await world.h.get(f"{A}/me")).status_code == 401  # no token: not authenticated


async def test_denied_audit_is_rate_limited(world: World) -> None:
    ana = await world.user("ana")
    for _ in range(30):
        await ana.get(f"{A}/cases")
    rows = await sql(world, "SELECT 1 FROM moderation_audit_log WHERE action = 'admin.denied'")
    assert len(rows) <= 20


async def test_role_permissions_are_enforced(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    me = (await mod.get(f"{A}/me")).json()
    assert me["roles"] == ["moderator"] and "case.read" in me["permissions"]
    assert "appeal.review" not in me["permissions"]
    for path in ("/audit", "/stats", "/appeals"):
        assert (await mod.get(f"{A}{path}")).status_code == 403
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    for path in ("/audit", "/stats", "/appeals", "/cases"):
        assert (await sup.get(f"{A}{path}")).status_code == 200
    tech = await world.staff("tech", AdminRole.ADMIN)
    assert (await tech.get(f"{A}/stats")).status_code == 200
    assert (await tech.get(f"{A}/audit")).status_code == 200
    assert (await tech.get(f"{A}/cases")).status_code == 403  # technical role: no case content


async def test_revocation_cuts_access_on_the_next_request(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    assert (await mod.get(f"{A}/cases")).status_code == 200
    await world.revoke(mod, AdminRole.MODERATOR)
    assert (await mod.get(f"{A}/cases")).status_code == 403  # same token, same session


async def test_suspended_moderator_has_no_access(world: World) -> None:
    case = await make_case(world)
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    peer = await world.staff("peer", AdminRole.MODERATOR)
    r = await case.act(
        who=sup, kind="restrict_publish", durationHours=24
    )  # control: not suspension
    assert r.status_code == 201
    # suspend `peer` through a case about them
    reporter = await world.user("rep2")
    await world.report(reporter, peer, "scam")
    page = (await sup.get(f"{A}/cases?category=scam")).json()["items"]
    target = page[0]["id"]
    await sup.post(f"{A}/cases/{target}/assign", {"assignee": "me"})
    version = (await sup.get(f"{A}/cases/{target}")).json()["case"]["version"]
    r = await sup.post(
        f"{A}/cases/{target}/actions",
        {
            "kind": "suspension_temporary",
            "reasonCode": "scam",
            "durationHours": 24,
            "expectedVersion": version,
            "confirm": True,
            "justification": "Justificación interna de prueba",
        },
    )
    assert r.status_code == 201, r.text
    # their sessions were revoked; even a fresh sign-in gets no administrative access
    login = await world.h.login(peer.email)
    token = login.json()["tokens"]["accessToken"]
    r = await world.h.get(f"{A}/cases", token=token)
    assert r.status_code == 403 and r.json()["code"] == "admin_forbidden"


async def test_no_endpoint_grants_roles(world: World) -> None:
    spec = (await world.h.get("/api/v1/openapi.json")).json()
    for path, methods in spec["paths"].items():
        if "/admin" in path:
            assert "grant" not in path.lower() and "role" not in path.lower(), path
            for method, op in methods.items():
                assert "grant" not in op.get("operationId", "").lower()
                assert method in ("get", "post"), (path, method)
    ana = await world.user("ana")
    for path in (f"{A}/grants", f"{A}/roles", f"{A}/me/roles"):
        r = await ana.post(path, {"role": "supervisor", "accountId": str(ana.id)})
        assert r.status_code in (404, 405)
    assert (await ana.get(f"{A}/me")).status_code == 403  # still nothing


async def test_enforced_environment_without_a_factor_is_refused(
    make_harness: HarnessFactory, tmp_path: Path
) -> None:
    h = make_harness(admin_mfa_enforced_envs=["test"], media_root=tmp_path)
    result = await h.ready_user("mod@example.com")
    token = result["tokens"]["accessToken"]
    r = await h.get(f"{A}/me", token=token)  # no role: the second factor is never mentioned
    assert r.status_code == 403 and r.json()["code"] == "admin_forbidden"
    async with h.app.state.sessionmaker() as s:
        account = uuid.UUID(result["account"]["id"])
        await grants.grant(s, account, AdminRole.MODERATOR, h.clock.now())
        await s.commit()
    r = await h.get(f"{A}/me", token=token)
    assert r.status_code == 403 and r.json()["code"] == "admin_mfa_not_enrolled"
    assert (await h.get(f"{A}/me")).status_code == 401  # authentication still comes first


async def test_reporters_are_never_exposed_to_moderators_or_the_reported(world: World) -> None:
    case = await make_case(world)
    blob = json.dumps(await case.detail())
    assert str(case.reporter.id) not in blob and case.reporter.email not in blob
    audit = await sql(
        world, "SELECT actor_id, resource_id, after, reason FROM moderation_audit_log"
    )
    assert str(case.reporter.id) not in json.dumps([dict(r._mapping) for r in audit], default=str)
    measures = json.dumps((await case.subject.get("/api/v1/me/measures")).json())
    assert str(case.reporter.id) not in measures


async def test_evidence_access_is_audited_and_never_cached(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    meta = await ben.photos.upload()
    from cupid_api.modules.safety.domain.vocabulary import TargetKind

    handle = world.resolver.link(TargetKind.RECOMMENDATION, ana, ben)
    r = await ana.post(
        "/api/v1/reports",
        {
            "target": {"kind": "photo", "id": handle["id"], "via": "recommendation", "position": 0},
            "category": "inappropriate_photos",
            "operationId": str(uuid.uuid4()),
        },
    )
    assert r.status_code == 201
    mod = await world.staff("mod", AdminRole.MODERATOR)
    case_id = (await mod.get(f"{A}/cases")).json()["items"][0]["id"]
    detail = (await mod.get(f"{A}/cases/{case_id}")).json()
    photo_ev = next(e for e in detail["evidence"] if e["kind"] == "photo_reference")
    assert photo_ev["sensitive"] is True
    one = await mod.get(f"{A}/evidence/{photo_ev['id']}")
    assert one.status_code == 200 and one.json()["hasPhoto"] is True
    img = await mod.get(f"{A}/evidence/{photo_ev['id']}/photo?variant=thumb")
    assert img.status_code == 200 and img.headers["cache-control"] == "no-store"
    assert img.headers["content-type"] == "image/webp" and len(img.content) > 100
    actions = [r.action for r in await sql(world, "SELECT action FROM moderation_audit_log")]
    assert "evidence.viewed" in actions and "evidence.photo_viewed" in actions
    assert (await mod.get(f"{A}/evidence/{uuid.uuid4()}")).status_code == 404
    _ = meta


async def test_photo_review_queue(world: World) -> None:
    ben = await world.user("ben")
    meta = await ben.photos.upload()
    mod = await world.staff("mod", AdminRole.MODERATOR)
    queue = (await mod.get(f"{A}/photos/review")).json()
    assert [i["photoId"] for i in queue["items"]] == [meta["id"]]
    assert "accountId" not in queue["items"][0]  # no free navigation to people
    img = await mod.get(f"{A}/photos/{meta['id']}/image")
    assert img.status_code == 200 and img.headers["cache-control"] == "no-store"
    r = await mod.post(f"{A}/photos/{meta['id']}/review", {"status": "approved"})
    assert r.status_code == 200
    assert (await mod.get(f"{A}/photos/review")).json()["items"] == []
    assert (await ben.photos.mine())[0]["moderationStatus"] == "approved"
    bad = await mod.post(f"{A}/photos/{meta['id']}/review", {"status": "removed"})
    assert bad.status_code == 422


async def test_account_view_is_minimal_and_audited(world: World) -> None:
    case = await make_case(world)
    await case.act(kind="restrict_contact", durationHours=24)
    r = await case.mod.get(f"{A}/accounts/{case.subject.id}")
    assert r.status_code == 200
    body = r.json()
    assert body["restrictions"][0]["kind"] == "contact" and len(body["cases"]) == 1
    assert "email" not in json.dumps(body).lower()
    assert (await case.mod.get(f"{A}/accounts/{uuid.uuid4()}")).status_code == 404
    rows = await sql(world, "SELECT 1 FROM moderation_audit_log WHERE action = 'account.viewed'")
    assert len(rows) == 1


async def test_stats_distinguish_reports_infractions_and_measures(world: World) -> None:
    case = await make_case(world)
    await case.act(kind="warning")
    await case.transition("resolved_actioned")
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    stats = (await sup.get(f"{A}/stats")).json()
    assert stats["reportsReceived"] == 1 and stats["confirmedInfractions"] == 1
    assert stats["measuresApplied"] == {"warning": 1}
    synthetic = (await sup.get(f"{A}/stats?includeSynthetic=true")).json()
    assert synthetic["includeSynthetic"] is True
    overview = (await case.mod.get(f"{A}/overview")).json()
    assert overview["casesByStatus"]["resolved_actioned"] == 1
