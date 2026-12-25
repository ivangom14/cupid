"""Phase 13 (B-08): `/admin/audit` follows the visibility of the cases it mentions (conflict of
interest and restricted cases). Real PostgreSQL."""

from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.matchmaking.helpers import Bed
from tests.security.phase8.helpers import admin_get, grant_role, open_case_about, staff, trio


def case_ids(page: dict[str, object]) -> set[str]:
    items = page["items"]
    assert isinstance(items, list)
    return {i["caseId"] for i in items if i.get("caseId")}


async def test_the_subject_of_a_case_never_reads_its_audit_entries(bed: Bed) -> None:
    t = await trio(bed)
    case_id = await open_case_about(bed, t)
    supervisor = await staff(bed, "sofia", AdminRole.SUPERVISOR)
    await admin_get(supervisor, f"/cases/{case_id}")  # leaves an audited read with the case id
    seen = await admin_get(supervisor, "/audit")
    assert seen.status_code == 200, seen.text
    assert case_id in case_ids(seen.json())
    # Ben (the subject) gets an administrative role: the entries about his own case disappear.
    await grant_role(bed, t.ben, AdminRole.SUPERVISOR)
    own = await admin_get(t.ben, "/audit")
    assert own.status_code == 200, own.text
    assert case_id not in case_ids(own.json())
    assert own.json()["items"]  # other entries (without that case) are still listed


async def test_the_reporter_does_not_read_them_either(bed: Bed) -> None:
    t = await trio(bed)
    case_id = await open_case_about(bed, t)
    await grant_role(bed, t.ana, AdminRole.SUPERVISOR)  # Ana reported Ben
    page = await admin_get(t.ana, "/audit")
    assert page.status_code == 200, page.text
    assert case_id not in case_ids(page.json())


async def test_restricted_cases_need_the_restricted_permission(bed: Bed) -> None:
    t = await trio(bed)
    case_id = await open_case_about(bed, t)
    await bed.sql("UPDATE moderation_cases SET restricted = true WHERE id = :c", c=case_id)
    technical = await staff(bed, "tomas", AdminRole.ADMIN)  # audit.read, no case.read*
    supervisor = await staff(bed, "sofia", AdminRole.SUPERVISOR)
    assert case_id not in case_ids((await admin_get(technical, "/audit")).json())
    assert case_id in case_ids((await admin_get(supervisor, "/audit")).json())
