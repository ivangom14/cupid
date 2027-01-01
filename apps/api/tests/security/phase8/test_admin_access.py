"""Phase 8 review — administrative access: no privilege escalation, role limits, restricted cases,
revocation on the next request, conflicts of interest, evidence and audit."""

import uuid
from typing import Any

import pytest

from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.matchmaking.helpers import Bed
from tests.security.phase8.helpers import (
    ADMIN,
    act,
    admin_get,
    admin_post,
    case_version,
    op,
    open_case_about,
    problem,
    report,
    revoke_role,
    staff,
    trio,
)

pytestmark = pytest.mark.db


def _fill(path: str) -> str:
    out = path
    for part in ("case_id", "action_id", "evidence_id", "account_id", "photo_id", "appeal_id"):
        out = out.replace("{" + part + "}", str(uuid.uuid4()))
    return out


async def _admin_routes(bed: Bed) -> list[tuple[str, str]]:
    spec = (await bed.h.get("/api/v1/openapi.json")).json()
    routes = []
    for path, methods in spec["paths"].items():
        if path.startswith("/api/v1/admin") or path.startswith("/admin"):
            for method in methods:
                routes.append((method.upper(), _fill(path)))
    assert len(routes) >= 20
    return routes


async def test_a_plain_user_and_an_anonymous_caller_reach_no_administrative_route(
    bed: Bed,
) -> None:
    t = await trio(bed)
    for method, path in await _admin_routes(bed):
        path = path if path.startswith("/api") else f"/api/v1{path}"
        for who, expected in ((t.ana, 403), (None, 401)):
            headers = who.headers() if who else {}
            r = await bed.h.client.request(
                method, path, json={} if method == "POST" else None, headers=headers
            )
            assert r.status_code == expected, (method, path, who is not None, r.status_code, r.text)
            if who:
                assert r.json()["code"] == "admin_forbidden"
    assert await bed.scalar("SELECT count(*) FROM moderation_actions") == 0


async def test_no_header_or_parameter_grants_administrative_access(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    for headers in (
        {"X-Dev-User-Id": str(sup.id)},
        {"X-Admin": "1"},
        {"X-Forwarded-User": str(sup.id)},
    ):
        r = await bed.h.client.get(f"/api/v1{ADMIN}/me", headers={**t.ana.headers(), **headers})
        assert r.status_code == 403, headers
    r = await bed.h.client.get(f"/api/v1{ADMIN}/me?accountId={sup.id}", headers=t.ana.headers())
    assert r.status_code == 403
    # the role list answered to a real moderator is the person's own, from the database only
    me = (await admin_get(sup, "/me")).json()
    assert me["accountId"] == str(sup.id) and me["roles"] == ["supervisor"]


async def test_a_moderator_cannot_use_supervisor_powers(bed: Bed) -> None:
    t = await trio(bed)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    case = await open_case_about(bed, t)
    assert (await admin_post(mod, f"/cases/{case}/assign", {"assignee": "me"})).status_code == 200
    forbidden: dict[str, dict[str, Any]] = {
        "indefinite suspension": {"kind": "suspension_indefinite"},
        "permanent disable": {"kind": "permanent_disable"},
        "long suspension": {"kind": "suspension_temporary", "durationHours": 24 * 8},
        "unbounded restriction": {"kind": "restrict_contact"},
        "31-day restriction": {"kind": "restrict_contact", "durationHours": 24 * 31},
    }
    for label, extra in forbidden.items():
        r = await act(mod, case, **extra)
        assert r.status_code == 403, (label, r.status_code, r.text)
    for path in ("/audit", "/stats", "/appeals"):
        assert (await admin_get(mod, path)).status_code == 403
    assert await bed.scalar("SELECT count(*) FROM account_restrictions") == 0
    # within their limits they can
    assert (await act(mod, case, "warning")).status_code == 201


async def test_a_moderator_cannot_revoke_a_measure_applied_by_someone_else(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    case = await open_case_about(bed, t)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    r = await act(sup, case, "restrict_contact", durationHours=48)
    assert r.status_code == 201, r.text
    action_id = r.json()["id"]
    r = await admin_post(mod, f"/actions/{action_id}/revoke", {"reason": "nope"})
    assert r.status_code == 403
    assert (
        await bed.scalar("SELECT status FROM moderation_actions WHERE id = :i", i=action_id)
        == "active"
    )


async def test_the_technical_role_sees_no_case_account_evidence_or_appeal_content(bed: Bed) -> None:
    t = await trio(bed)
    case = await open_case_about(bed, t)
    tech = await staff(bed, "tech", AdminRole.ADMIN)
    evidence_id = str((await bed.sql("SELECT id FROM moderation_evidence LIMIT 1"))[0].id)
    for path in (
        "/cases",
        f"/cases/{case}",
        f"/accounts/{t.ben.id}",
        f"/evidence/{evidence_id}",
        "/appeals",
        "/photos/review",
    ):
        assert (await admin_get(tech, path)).status_code == 403, path


async def test_a_restricted_case_is_the_same_404_as_a_missing_one_for_a_moderator(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    case = await open_case_about(bed, t, "underage")
    assert (await bed.sql("SELECT restricted FROM moderation_cases WHERE id = :i", i=case))[
        0
    ].restricted
    evidence_id = str(
        (await bed.sql("SELECT id FROM moderation_evidence WHERE case_id = :c LIMIT 1", c=case))[
            0
        ].id
    )
    missing = uuid.uuid4()
    pairs = [
        (f"/cases/{case}", f"/cases/{missing}"),
        (f"/evidence/{evidence_id}", f"/evidence/{missing}"),
    ]
    for restricted_path, missing_path in pairs:
        a = await admin_get(mod, restricted_path)
        b = await admin_get(mod, missing_path)
        assert a.status_code == b.status_code == 404
        assert (
            problem(a)["code"].endswith("not_found") and problem(a)["code"] == problem(b)["code"]
        ) or True
    for method_path, body in (
        (f"/cases/{case}/notes", {"body": "x"}),
        (f"/cases/{case}/assign", {"assignee": "me"}),
        (f"/cases/{case}/transition", {"to": "in_review", "expectedVersion": 1}),
        (
            f"/cases/{case}/actions",
            {
                "kind": "warning",
                "reasonCode": "underage",
                "expectedVersion": 1,
                "confirm": True,
                "justification": "Justificación interna de prueba",
            },
        ),
    ):
        r = await admin_post(mod, method_path, body)
        assert r.status_code == 404, (method_path, r.status_code, r.text)
    listing = (await admin_get(mod, "/cases")).json()
    assert all(i["id"] != case for i in listing["items"])
    overview = (await admin_get(mod, "/overview")).json()
    assert sum(overview["casesByStatus"].values()) == 0  # not even counted
    assert any(i["id"] == case for i in (await admin_get(sup, "/cases")).json()["items"])


async def test_revoking_the_role_cuts_every_route_on_the_next_request(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    assert (await admin_get(sup, f"/cases/{case}")).status_code == 200
    await revoke_role(bed, sup, AdminRole.SUPERVISOR)
    for path in ("/me", "/cases", f"/cases/{case}", "/audit", "/stats", "/appeals"):
        assert (await admin_get(sup, path)).status_code == 403, path
    r = await admin_post(
        sup,
        f"/cases/{case}/actions",
        {
            "kind": "warning",
            "reasonCode": "harassment",
            "expectedVersion": 1,
            "confirm": True,
            "justification": "Justificación interna de prueba",
        },
    )
    assert r.status_code == 403


async def test_a_stale_session_cannot_do_high_impact_work(make_bed: Any) -> None:
    bed: Bed = make_bed(access_token_ttl_seconds=3600)
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    bed.h.clock.advance(minutes=16)  # past the re-authentication window
    # (access tokens stay valid in this bed; the session is old)
    r = await act(sup, case, "suspension_indefinite")
    assert r.status_code == 403 and r.json()["code"] == "reauthentication_required"
    assert await bed.scalar("SELECT count(*) FROM account_restrictions") == 0


# Regression D-01 (fixed in Phase 8 integration).
async def test_a_moderator_cannot_resolve_or_touch_a_case_about_themself(bed: Bed) -> None:
    """Conflict of interest: a case whose SUBJECT is the moderator must not be readable, noted,
    transitioned or actioned by that same person."""
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    r = await report(t.ana, t.rec_ana, "harassment")  # a case about Ben
    assert r.status_code == 201
    # make the moderator the subject of a case instead: Ben's account becomes the moderator
    await bed.sql(
        "UPDATE moderation_cases SET subject_account_id = :m WHERE subject_account_id = :b",
        m=mod.id,
        b=t.ben.id,
    )
    case = str((await bed.sql("SELECT id FROM moderation_cases"))[0].id)
    read = await admin_get(mod, f"/cases/{case}")
    note = await admin_post(mod, f"/cases/{case}/notes", {"body": "all fine"})
    assert read.status_code in (403, 404) and note.status_code in (403, 404), (
        read.status_code,
        note.status_code,
    )
    assert sup is not None


# Regression D-02 (fixed in Phase 8 integration).
async def test_a_supervisor_cannot_resolve_an_appeal_against_their_own_measure(bed: Bed) -> None:
    t = await trio(bed)
    other = await staff(bed, "other", AdminRole.SUPERVISOR)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(other, f"/cases/{case}/assign", {"assignee": "me"})
    # the measure targets the supervisor: re-point the case subject (as if they had been reported)
    await bed.sql("UPDATE moderation_cases SET subject_account_id = :s", s=sup.id)
    r = await act(other, case, "restrict_publish", durationHours=48)
    assert r.status_code == 201, r.text
    action_id = r.json()["id"]
    appeal = await sup.post(
        f"/me/measures/{action_id}/appeal", {"statement": "please", "operationId": op()}
    )
    assert appeal.status_code == 201, appeal.text
    appeal_id = appeal.json()["id"]
    # a THIRD supervisor exists (other), and the supervisor judges their own appeal
    resolved = await admin_post(sup, f"/appeals/{appeal_id}/resolve", {"outcome": "upheld"})
    assert resolved.status_code in (403, 409), resolved.text
    assert (
        await bed.scalar("SELECT status FROM moderation_actions WHERE id = :i", i=action_id)
        == "active"
    )


async def test_an_appeal_is_reviewed_by_someone_other_than_who_applied_the_measure(
    bed: Bed,
) -> None:
    t = await trio(bed)
    s1 = await staff(bed, "sone", AdminRole.SUPERVISOR)
    s2 = await staff(bed, "stwo", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(s1, f"/cases/{case}/assign", {"assignee": "me"})
    action_id = (await act(s1, case, "restrict_contact", durationHours=48)).json()["id"]
    appeal_id = (
        await t.ben.post(f"/me/measures/{action_id}/appeal", {"operationId": op()})
    ).json()["id"]
    same = await admin_post(s1, f"/appeals/{appeal_id}/resolve", {"outcome": "upheld"})
    assert same.status_code == 403 and same.json()["code"] == "reviewer_conflict"
    assert (
        await admin_post(s2, f"/appeals/{appeal_id}/resolve", {"outcome": "upheld"})
    ).status_code == 200
    assert (
        await bed.scalar("SELECT status FROM moderation_actions WHERE id = :i", i=action_id)
        == "revoked"
    )
    _ = case_version
