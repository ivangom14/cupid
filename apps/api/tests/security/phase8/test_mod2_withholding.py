"""ADR 0035: the photo or message reported as child sexual exploitation is never served to anyone
(supervisors included), and measures remain possible without viewing it."""

from typing import Any

from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.chat.helpers import connected, send_direct
from tests.matchmaking.helpers import Bed, write_photo_files
from tests.security.phase8.helpers import (
    act,
    admin_get,
    admin_post,
    report,
    staff,
    trio,
)

CSAE = "child_sexual_exploitation"
MARKER = "CONTENIDO-RETENIDO"


async def case_of(bed: Bed, category: str) -> str:
    rows = await bed.sql("SELECT case_id FROM moderation_reports WHERE category = :c", c=category)
    return str(rows[0].case_id)


async def evidence_of(bed: Bed, kind: str) -> list[Any]:
    return await bed.sql("SELECT id, case_id FROM moderation_evidence WHERE kind = :k", k=kind)


async def assert_withheld(response: Any) -> None:
    assert response.status_code == 403, response.text
    assert response.json()["code"] == "evidence_withheld"


async def test_a_reported_photo_is_withheld_everywhere_but_can_be_removed(bed: Bed) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    for who, rec, category in (
        (t.ana, t.rec_ana, CSAE),
        (t.ana, t.rec_ana, "inappropriate_photos"),
    ):
        r = await report(who, rec, category, kind="photo", via="recommendation", position=0)
        assert r.status_code == 201, r.text
    case = await case_of(bed, CSAE)
    detail = (await admin_get(sup, f"/cases/{case}")).json()
    assert detail["contentWithheld"] is True and detail["subjectPhotoId"]
    photo_id = detail["subjectPhotoId"]
    assert all(e["withheld"] for e in detail["evidence"] if e["kind"] == "photo_reference")

    refs = await evidence_of(bed, "photo_reference")
    assert len(refs) == 2  # the same photo, also evidence of an ordinary case
    for ref in refs:
        who = sup if str(ref.case_id) == case else mod
        await assert_withheld(await admin_get(who, f"/evidence/{ref.id}"))
        await assert_withheld(await admin_get(who, f"/evidence/{ref.id}/photo"))
    await assert_withheld(await admin_get(sup, f"/photos/{photo_id}/image"))
    await assert_withheld(
        await admin_post(sup, f"/photos/{photo_id}/review", {"status": "approved"})
    )
    # Restricted: not even listed to a plain moderator; flagged as withheld to a supervisor.
    assert photo_id not in str((await admin_get(mod, "/photos/review")).json())
    queue = (await admin_get(sup, "/photos/review")).json()["items"]
    assert all(i["withheld"] for i in queue if i["photoId"] == photo_id)
    denied = await bed.sql(
        "SELECT result FROM moderation_audit_log WHERE action = 'evidence.withheld'"
    )
    assert len(denied) == 6 and {r.result for r in denied} == {"denied"}

    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    r = await act(sup, case, "content_removal", CSAE, target={"photoId": photo_id})
    assert r.status_code == 201, r.text
    assert (
        await bed.scalar("SELECT moderation_status FROM profile_photos WHERE id = :p", p=photo_id)
        == "removed"
    )


async def test_a_photo_reported_as_intimate_is_decided_only_by_supervisors(bed: Bed) -> None:
    """Security review (Phase 15, second pass): whoever may not view a restricted photo may not
    approve it either, and it is not listed in their review queue."""
    t = await trio(bed)
    await write_photo_files(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    r = await report(
        t.ana, t.rec_ana, "non_consensual_intimate", kind="photo", via="recommendation", position=0
    )
    assert r.status_code == 201, r.text
    photo_id = str((await bed.sql("SELECT resource_ref FROM moderation_reports"))[0].resource_ref)
    await bed.sql(
        "UPDATE profile_photos SET moderation_status = 'not_reviewed' WHERE id = :p", p=photo_id
    )
    assert photo_id not in str((await admin_get(mod, "/photos/review")).json())
    assert photo_id in str((await admin_get(sup, "/photos/review")).json())
    assert (await admin_get(mod, f"/photos/{photo_id}/image")).status_code == 404
    for status in ("approved", "rejected"):
        r = await admin_post(mod, f"/photos/{photo_id}/review", {"status": status})
        assert r.status_code == 404, r.text
    r = await admin_post(sup, f"/photos/{photo_id}/review", {"status": "rejected"})
    assert r.status_code == 200, r.text


async def test_a_reported_message_is_withheld_but_the_account_can_be_suspended(bed: Bed) -> None:
    ana, ben, conv = await connected(bed)
    bad = await send_direct(bed, ben.id, conv, MARKER)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    mod = await staff(bed, "mod", AdminRole.MODERATOR)
    for category in (CSAE, "harassment"):
        r = await ana.post(
            "/reports",
            {
                "target": {"kind": "message", "id": str(bad.message.id)},
                "category": category,
                "operationId": f"00000000-0000-4000-8000-{len(category):012d}",
            },
        )
        assert r.status_code == 201, r.text
    case = await case_of(bed, CSAE)
    assert (await admin_get(mod, f"/cases/{case}")).status_code == 404
    ordinary = await case_of(bed, "harassment")
    for row in await evidence_of(bed, "message_snapshot"):
        who = sup if str(row.case_id) == case else mod  # same message in the ordinary case
        await assert_withheld(await admin_get(who, f"/evidence/{row.id}"))
    for path in (f"/cases/{case}", f"/cases/{ordinary}", "/cases", "/audit"):
        assert MARKER not in (await admin_get(sup, path)).text
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    r = await act(sup, case, "suspension_indefinite", CSAE)
    assert r.status_code == 201, r.text
