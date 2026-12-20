"""Cases: queue, detail with pseudonymous reporters, assignment, transitions (ADR 0022 §4-§5)."""

import json
import uuid

from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.moderation.conftest import A, World, make_case, sql


async def test_queue_orders_by_priority_and_filters(world: World) -> None:
    ana, ben, cai = await world.user("ana"), await world.user("ben"), await world.user("cai")
    await world.report(ana, ben, "spam")
    await world.report(ana, cai, "threats")
    mod = await world.staff("mod", AdminRole.MODERATOR)
    page = (await mod.get(f"{A}/cases")).json()
    assert [c["category"] for c in page["items"]] == ["threats", "spam"]
    only = (await mod.get(f"{A}/cases?priority=3")).json()["items"]
    assert [c["category"] for c in only] == ["spam"]
    assert (await mod.get(f"{A}/cases?assignee=none")).json()["items"]
    assert (await mod.get(f"{A}/cases?assignee=me")).json()["items"] == []
    first = (await mod.get(f"{A}/cases?limit=1")).json()
    assert first["nextCursor"]
    second = (await mod.get(f"{A}/cases?limit=1&cursor={first['nextCursor']}")).json()
    assert second["items"][0]["category"] == "spam" and second["nextCursor"] is None


async def test_restricted_cases_only_for_supervisors(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    await world.report(ana, ben, "underage")
    mod = await world.staff("mod", AdminRole.MODERATOR)
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    assert (await mod.get(f"{A}/cases")).json()["items"] == []
    items = (await sup.get(f"{A}/cases")).json()["items"]
    assert len(items) == 1 and items[0]["restricted"] is True
    case_id = items[0]["id"]
    # uniform 404 for the moderator, never «forbidden»
    assert (await mod.get(f"{A}/cases/{case_id}")).status_code == 404
    assert (await mod.post(f"{A}/cases/{case_id}/assign", {"assignee": "me"})).status_code == 404
    assert (await sup.get(f"{A}/cases/{case_id}")).status_code == 200
    overview = (await mod.get(f"{A}/overview")).json()
    assert sum(overview["casesByStatus"].values()) == 0


async def test_detail_pseudonymises_reporters(world: World) -> None:
    ben = await world.user("ben")
    reporters = [await world.user(f"r{i}") for i in range(3)]
    for r in reporters:
        assert (
            await world.report(r, ben, "scam", description=f"nota de {r.email}")
        ).status_code == 201
    mod = await world.staff("mod", AdminRole.MODERATOR)
    case_id = (await mod.get(f"{A}/cases")).json()["items"][0]["id"]
    detail = (await mod.get(f"{A}/cases/{case_id}")).json()
    assert [r["reporter"] for r in detail["reports"]] == [f"Denunciante {i}" for i in (1, 2, 3)]
    raw = json.dumps(detail)
    for r in reporters:
        assert str(r.id) not in raw
    assert detail["case"]["reportCount"] == 3
    assert {e["kind"] for e in detail["evidence"]} >= {"interaction_reference"}
    # the consultation is audited
    rows = await sql(world, "SELECT 1 FROM moderation_audit_log WHERE action = 'case.viewed'")
    assert len(rows) == 1


async def test_assignment_starts_review(world: World) -> None:
    case = await make_case(world, assigned=False)
    d = await case.detail()
    assert d["case"]["status"] == "open" and d["case"]["version"] == 1
    await case.assign_me()
    d = await case.detail()
    assert d["case"]["status"] == "in_review" and d["case"]["assignee"] == str(case.mod.id)
    assert d["case"]["version"] == 2
    rows = await sql(world, "SELECT first_reviewed_at FROM moderation_cases")
    assert rows[0].first_reviewed_at is not None
    reports = await sql(world, "SELECT status FROM moderation_reports")
    assert reports[0].status == "in_review"
    assert (await case.reporter.get("/api/v1/reports")).json()["items"][0]["status"] == "in_review"


async def test_reassign_needs_supervisor(world: World) -> None:
    case = await make_case(world)
    other = await world.staff("mod2", AdminRole.MODERATOR)
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    r = await case.mod.post(f"{A}/cases/{case.id}/assign", {"assignee": str(other.id)})
    assert r.status_code == 403 and r.json()["code"] == "admin_forbidden"
    r = await sup.post(f"{A}/cases/{case.id}/assign", {"assignee": str(other.id)})
    assert r.status_code == 200 and r.json()["assignee"] == str(other.id)
    # cannot assign to somebody without access to the case
    stranger = await world.user("stranger")
    r = await sup.post(f"{A}/cases/{case.id}/assign", {"assignee": str(stranger.id)})
    assert r.status_code == 404


async def test_transitions_are_validated_in_the_server(world: World) -> None:
    case = await make_case(world)
    r = await case.transition("closed")
    assert r.status_code == 409 and r.json()["code"] == "invalid_transition"
    r = await case.transition("open")
    assert r.status_code == 409
    r = await case.transition("resolved_no_violation")  # no decision recorded
    assert r.status_code == 409 and r.json()["code"] == "decision_required"
    r = await case.transition("awaiting_info")
    assert r.status_code == 200 and r.json()["status"] == "awaiting_info"
    r = await case.transition("in_review")
    assert r.status_code == 200
    stale = await case.mod.post(
        f"{A}/cases/{case.id}/transition", {"to": "escalated", "expectedVersion": 1}
    )
    assert stale.status_code == 409 and stale.json()["code"] == "version_conflict"
    assert stale.json()["currentVersion"] >= 3


async def test_resolve_close_and_reopen_rules(world: World) -> None:
    case = await make_case(world)
    r = await case.act(kind="no_violation")
    assert r.status_code == 201, r.text
    r = await case.transition("resolved_actioned")  # decision is no_violation → mismatch
    assert r.status_code == 409 and r.json()["code"] == "decision_required"
    assert (await case.transition("resolved_no_violation")).status_code == 200
    assert (await case.reporter.get("/api/v1/reports")).json()["items"][0]["status"] == "closed"
    # a moderator cannot reopen; a supervisor can, and the history is kept
    r = await case.transition("in_review")
    assert r.status_code == 403
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    r = await case.transition("in_review", who=sup)
    assert r.status_code == 200
    kinds = [e["kind"] for e in (await case.detail(sup))["events"]]
    assert "reopened" in kinds and kinds.count("status_changed") >= 2
    assert (await case.transition("resolved_no_violation", who=sup)).status_code == 200
    assert (await case.transition("closed")).status_code == 200
    rows = await sql(world, "SELECT closed_at, retention_until FROM moderation_cases")
    assert rows[0].closed_at is not None and rows[0].retention_until is not None
    assert (await case.transition("in_review", who=sup)).status_code == 409  # closed is final


async def test_escalation_is_for_supervisors(world: World) -> None:
    case = await make_case(world)
    assert (await case.transition("escalated")).status_code == 200
    assert (await case.transition("in_review")).status_code == 403
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    assert (await case.transition("in_review", who=sup)).status_code == 200


async def test_notes_are_internal(world: World) -> None:
    case = await make_case(world)
    r = await case.mod.post(f"{A}/cases/{case.id}/notes", {"body": "nota interna de prueba"})
    assert r.status_code == 201
    assert (await case.mod.post(f"{A}/cases/{case.id}/notes", {"body": ""})).status_code == 422
    assert [n["body"] for n in (await case.detail())["notes"]] == ["nota interna de prueba"]
    assert "interna" not in json.dumps((await case.subject.get("/api/v1/me/measures")).json())
    audit = await sql(
        world, "SELECT after, reason FROM moderation_audit_log WHERE action='case.note_added'"
    )
    assert "interna" not in json.dumps([dict(r._mapping) for r in audit])  # text never audited


async def test_unknown_case_is_404_and_bad_ids_422(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    assert (await mod.get(f"{A}/cases/{uuid.uuid4()}")).status_code == 404
    assert (await mod.get(f"{A}/cases/not-a-uuid")).status_code == 422
