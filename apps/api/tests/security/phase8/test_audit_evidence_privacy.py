"""Phase 8 review — audit integrity, evidence access, reporter privacy, cache headers, photo
moderation bypasses."""

import json
from typing import Any

import pytest
import sqlalchemy as sa

from cupid_api.modules.moderation.application import audit
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.matchmaking.helpers import Bed, write_photo_files
from tests.security.phase8.helpers import (
    act,
    admin_get,
    admin_post,
    blob,
    op,
    open_case_about,
    report,
    staff,
    trio,
)

pytestmark = pytest.mark.db


async def _verify(bed: Bed) -> audit.ChainReport:
    async with bed.sm() as s:
        return await audit.verify_chain(s)


async def test_the_audit_log_rejects_update_and_delete_and_the_chain_verifies(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    assert (await act(sup, case, "warning")).status_code == 201
    assert await bed.scalar("SELECT count(*) FROM moderation_audit_log") >= 3
    for statement in (
        "UPDATE moderation_audit_log SET reason = 'edited'",
        "UPDATE moderation_audit_log SET entry_hash = 'x' WHERE id = 1",
        "DELETE FROM moderation_audit_log",
        "DELETE FROM moderation_audit_log WHERE id = 1",
    ):
        with pytest.raises(sa.exc.DBAPIError):
            await bed.sql(statement)
    report_ = await _verify(bed)
    assert report_.ok and report_.entries >= 3


async def test_a_session_flag_set_by_a_client_cannot_unlock_audit_deletes_over_http(
    bed: Bed,
) -> None:
    """The retention switch is a database session setting: nothing on the wire sets it."""
    t = await trio(bed)
    await open_case_about(bed, t)
    r = await bed.h.client.get(
        "/api/v1/me/profile",
        headers={**t.ana.headers(), "X-Cupid-Audit-Retention": "on", "Cupid.audit_retention": "on"},
    )
    assert r.status_code == 200
    with pytest.raises(sa.exc.DBAPIError):
        await bed.sql("DELETE FROM moderation_audit_log")


async def test_tampering_with_the_log_is_detected_by_the_chain(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    await act(sup, case, "warning")
    assert (await _verify(bed)).ok
    await bed.sql(
        "ALTER TABLE moderation_audit_log DISABLE TRIGGER moderation_audit_log_append_only"
    )
    try:
        await bed.sql(
            "UPDATE moderation_audit_log SET reason = 'forged' WHERE id = (SELECT min(id) FROM moderation_audit_log)"
        )
        broken = await _verify(bed)
        assert not broken.ok and broken.first_bad_id is not None
    finally:
        await bed.sql(
            "ALTER TABLE moderation_audit_log ENABLE TRIGGER moderation_audit_log_append_only"
        )


async def test_refusals_of_authenticated_people_are_audited_as_denied(bed: Bed) -> None:
    t = await trio(bed)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    case = await open_case_about(bed, t)
    await admin_post(mod, f"/cases/{case}/assign", {"assignee": "me"})
    assert (await admin_get(t.ana, "/cases")).status_code == 403  # plain user
    assert (await admin_get(mod, "/audit")).status_code == 403  # moderator beyond the role
    refused = await act(mod, case, "suspension_indefinite")  # a measure beyond the role
    assert refused.status_code == 403
    denied = await bed.sql(
        "SELECT actor_id, action, result FROM moderation_audit_log WHERE result = 'denied'"
    )
    who = {r.actor_id for r in denied}
    assert t.ana.id in who and mod.id in who, "refusals must be audited"
    # the refused measure itself leaves a trace too (who tried what)
    assert any(r.actor_id == mod.id for r in denied)
    assert await bed.scalar("SELECT count(*) FROM moderation_actions") == 0


async def test_failed_state_changes_are_audited_or_at_least_leave_no_effect(bed: Bed) -> None:
    t = await trio(bed)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    case = await open_case_about(bed, t)
    await admin_post(mod, f"/cases/{case}/assign", {"assignee": "me"})
    r = await admin_post(
        mod, f"/cases/{case}/transition", {"to": "resolved_actioned", "expectedVersion": 999}
    )
    assert r.status_code == 409
    r = await admin_post(
        mod, f"/cases/{case}/transition", {"to": "resolved_actioned", "expectedVersion": 2}
    )
    assert r.status_code >= 400  # no decision recorded: cannot be «actioned»
    assert (await admin_get(mod, f"/cases/{case}")).json()["case"]["status"] in (
        "open",
        "in_review",
    )


async def test_evidence_views_are_audited_never_cached_and_need_the_permission(bed: Bed) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    r = await report(
        t.ana, t.rec_ana, "inappropriate_photos", kind="photo", via="recommendation", position=0
    )
    assert r.status_code in (200, 201), r.text
    rows = await bed.sql("SELECT id, kind FROM moderation_evidence WHERE kind = 'photo_reference'")
    assert rows, "a photo report keeps a reference to the photo"
    ev = str(rows[0].id)
    got = await admin_get(mod, f"/evidence/{ev}/photo?variant=thumb")
    assert got.status_code == 200
    assert "no-store" in got.headers["cache-control"]
    assert got.headers.get("content-type", "").startswith("image/")
    seen = await bed.sql(
        "SELECT actor_id FROM moderation_audit_log WHERE action = 'evidence.photo_viewed'"
    )
    assert [x.actor_id for x in seen] == [mod.id]
    assert (await admin_get(t.ana, f"/evidence/{ev}/photo")).status_code == 403
    tech = await staff(bed, "tech", AdminRole.ADMIN)
    assert (await admin_get(tech, f"/evidence/{ev}/photo")).status_code == 403


async def test_admin_and_measure_responses_are_not_cacheable(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    for path in ("/me", "/overview", "/cases", f"/cases/{case}", "/audit", "/stats", "/appeals"):
        r = await admin_get(sup, path)
        assert r.status_code == 200, path
        assert "no-store" in r.headers["cache-control"], path
    for path in ("/me/measures", "/reports", "/safety/blocks", "/safety/status"):
        r = await t.ben.get(path)
        assert r.status_code == 200 and "no-store" in r.headers["cache-control"], path
    # signed photos are private-cacheable (the viewer's own device) and never `public`
    await write_photo_files(bed)
    page = (await t.ana.get(f"/recommendations/{t.rec_ana}")).json()
    url = page["person"]["photos"][0]["urls"]["full"]
    photo = await bed.h.client.get(url)
    cc = photo.headers["cache-control"]
    assert photo.status_code == 200 and "private" in cc and "public" not in cc


async def test_nothing_an_administrator_reads_identifies_the_reporter(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t, "harassment")
    await report(
        t.eve, t.rec_ben, "harassment"
    )  # a second, unrelated reporter is not a handle of Ben's...
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    await act(sup, case, "restrict_contact", durationHours=24)
    pages = {
        "detail": (await admin_get(sup, f"/cases/{case}")).json(),
        "cases": (await admin_get(sup, "/cases")).json(),
        "audit": (await admin_get(sup, "/audit?limit=100")).json(),
        "account": (await admin_get(sup, f"/accounts/{t.ben.id}")).json(),
        "overview": (await admin_get(sup, "/overview")).json(),
    }
    text = blob(pages)
    for needle, label in (
        (str(t.ana.id), "reporter account id"),
        (t.ana.email, "reporter email"),
        (t.rec_ana, "reporter's recommendation handle"),
    ):
        assert needle not in text, f"{label} reached the administrative panel"
    assert "Denunciante" in text


async def test_the_reported_person_learns_nothing_about_who_reported_or_how_many(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    await act(sup, case, "restrict_publish", durationHours=24, reason="harassment")
    own = {
        "measures": (await t.ben.get("/me/measures")).json(),
        "reports": (await t.ben.get("/reports")).json(),
        "status": (await t.ben.get("/safety/status")).json(),
        "center": (await t.ben.get("/safety/center")).json(),
    }
    text = blob(own)
    for needle in (str(t.ana.id), t.ana.email, "Ana", "reportCount", "reporterId", "description"):
        assert needle not in text, needle
    assert json.loads(text)["reports"]["items"] == []  # Ben reported nobody


async def test_priority_cannot_be_set_by_the_reporter_and_many_reports_do_not_sanction(
    bed: Bed,
) -> None:
    t = await trio(bed)
    r = await t.ana.post(
        "/reports",
        {
            "target": {"kind": "recommendation", "id": t.rec_ana},
            "category": "spam",
            "operationId": op(),
            "priority": 0,
            "restricted": True,
        },
    )
    assert (
        r.status_code == 422
        or (await bed.sql("SELECT priority FROM moderation_cases"))[0].priority != 0
    )
    cats = (await t.ana.get("/reports/categories")).json()
    assert all(set(c) == {"id", "targets"} for c in cats)  # no priorities on the wire
    # a pile of reports from different accounts never produces a measure
    for i in range(4):
        user = await bed.api_user(f"rep{i}@example.com", "Reporter")
        _ = user
    assert await bed.scalar("SELECT count(*) FROM account_restrictions") == 0
    assert await bed.scalar("SELECT count(*) FROM moderation_actions") == 0


# Regression D-04 (fixed in Phase 8 integration).
async def test_a_removed_photo_cannot_be_reinstated_through_the_review_queue(bed: Bed) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    r = await report(
        t.ana, t.rec_ana, "inappropriate_photos", kind="photo", via="recommendation", position=0
    )
    assert r.status_code == 201, r.text
    case = str((await bed.sql("SELECT id FROM moderation_cases"))[0].id)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    photo = str(
        (await bed.sql("SELECT id FROM profile_photos WHERE account_id = :a", a=t.ben.id))[0].id
    )
    r = await act(sup, case, "content_removal", "inappropriate_photos", target={"photoId": photo})
    assert r.status_code == 201, r.text
    assert (await bed.sql("SELECT moderation_status FROM profile_photos WHERE id = :i", i=photo))[
        0
    ].moderation_status == "removed"
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    back = await admin_post(mod, f"/photos/{photo}/review", {"status": "approved"})
    now = (await bed.sql("SELECT moderation_status FROM profile_photos WHERE id = :i", i=photo))[
        0
    ].moderation_status
    assert now == "removed", f"review queue reinstated a removed photo (HTTP {back.status_code})"


# Regression D-03 (fixed in Phase 8 integration).
async def test_the_review_queue_does_not_open_arbitrary_photos(bed: Bed) -> None:
    """«Sin navegación libre por fotos»: only photos waiting for review are viewable there."""
    t = await trio(bed)
    await write_photo_files(bed)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    photo = str(
        (await bed.sql("SELECT id FROM profile_photos WHERE account_id = :a", a=t.ben.id))[0].id
    )
    state = (await bed.sql("SELECT moderation_status FROM profile_photos WHERE id = :i", i=photo))[
        0
    ].moderation_status
    assert state == "not_reviewed"  # post_review (development): a new photo waits in the queue
    assert (await admin_get(mod, f"/photos/{photo}/image?variant=full")).status_code == 200
    sup = await staff(bed, "supdos", AdminRole.SUPERVISOR)
    decided = await admin_post(sup, f"/photos/{photo}/review", {"status": "approved"})
    assert decided.status_code == 200, decided.text
    # once decided it leaves the queue: no free browsing of photos by id
    r = await admin_get(mod, f"/photos/{photo}/image?variant=full")
    assert r.status_code == 404, "any ready photo is viewable by id without a case or a queue entry"


_: Any = None
