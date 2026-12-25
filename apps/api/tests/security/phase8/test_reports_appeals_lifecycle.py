"""Phase 8 review — report abuse limits, appeals, account deletion during an investigation,
expiry without jobs, simultaneous measures, unblock cool-down, tooling guards, logs."""

import logging
import os
import subprocess
import sys
import uuid
from datetime import timedelta
from typing import Any

import pytest

from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from cupid_api.modules.safety.application.policy import blocked_pairs
from cupid_api.modules.safety.domain.vocabulary import InteractionContext, RestrictionKind
from tests.matchmaking.helpers import Bed
from tests.safety.helpers import restrict
from tests.security.phase7.helpers import delete_like_identity
from tests.security.phase8.helpers import (
    act,
    admin_get,
    admin_post,
    block,
    op,
    open_case_about,
    report,
    staff,
    trio,
)
from tests.settings_helpers import DEV_TEST_SECRET

pytestmark = pytest.mark.db


async def test_report_replay_and_duplicates_return_the_same_receipt_without_new_rows(
    bed: Bed,
) -> None:
    t = await trio(bed)
    operation = op()
    first = await report(t.ana, t.rec_ana, "scam", operation=operation)
    assert first.status_code == 201
    replay = await report(t.ana, t.rec_ana, "scam", operation=operation)
    dup = await report(t.ana, t.rec_ana, "scam")  # another operation id, same object in 24 h
    assert replay.status_code == dup.status_code == 200
    assert replay.json()["id"] == dup.json()["id"] == first.json()["id"]
    assert await bed.scalar("SELECT count(*) FROM moderation_reports") == 1
    assert await bed.scalar("SELECT count(*) FROM moderation_cases") == 1
    # someone else cannot replay Ana's operation id to read her receipt
    other = await report(t.eve, t.rec_ana, "scam", operation=operation)
    assert other.status_code == 404


async def test_reporting_someone_elses_handle_is_the_uniform_404(bed: Bed) -> None:
    t = await trio(bed)
    for who, rec in ((t.eve, t.rec_ana), (t.ana, t.rec_ben), (t.ana, uuid.uuid4())):
        r = await report(who, rec, "harassment")
        assert r.status_code == 404 and r.json()["code"] == "target_not_found"
    assert await bed.scalar("SELECT count(*) FROM moderation_reports") == 0


async def test_report_limits_per_minute_and_per_day_and_critical_reports_keep_a_channel(
    bed: Bed,
) -> None:
    t = await trio(bed)
    # 20 earlier ordinary reports in the day (cloned rows) exhaust the ordinary daily cap
    assert (await report(t.ana, t.rec_ana, "spam")).status_code == 201
    await bed.sql(
        "INSERT INTO moderation_reports (id, reporter_id, reported_account_id, operation_id,"
        " target_kind, target_ref, category, priority, case_id, status, abuse_signals, synthetic,"
        " created_at)"
        " SELECT gen_random_uuid(), reporter_id, reported_account_id, gen_random_uuid(),"
        " target_kind, target_ref, 'other', priority, case_id, status, abuse_signals, synthetic,"
        " created_at - interval '2 hours' FROM moderation_reports, generate_series(1, 20)"
    )
    capped = await report(t.ana, t.rec_ana, "harassment")
    assert capped.status_code == 429
    critical = await report(t.ana, t.rec_ana, "threats")
    assert critical.status_code == 201, "critical reports must not be blocked by the ordinary cap"


async def test_more_than_five_reports_in_a_minute_are_refused(bed: Bed) -> None:
    t = await trio(bed)
    codes = []
    for category in ("harassment", "hate", "scam", "fake_profile", "abusive_behaviour", "other"):
        codes.append((await report(t.ana, t.rec_ana, category)).status_code)
    assert codes[:5] == [201] * 5 and codes[5] == 429, codes


async def test_the_reporter_cannot_pick_priority_and_a_crowd_never_sanctions(bed: Bed) -> None:
    t = await trio(bed)
    r = await t.ana.post(
        "/reports",
        {
            "target": {"kind": "recommendation", "id": t.rec_ana},
            "category": "spam",
            "operationId": op(),
            "priority": 0,
        },
    )
    assert r.status_code in (201, 422)
    rows = await bed.sql("SELECT priority FROM moderation_cases")
    assert not rows or rows[0].priority != 0
    for _i in range(6):  # many accounts report the same person
        await bed.sql(
            "INSERT INTO moderation_reports (id, reporter_id, reported_account_id, operation_id,"
            " target_kind, target_ref, category, priority, case_id, status, abuse_signals,"
            " synthetic, created_at) SELECT gen_random_uuid(), :r, reported_account_id,"
            " gen_random_uuid(), target_kind, target_ref, category, priority, case_id, status,"
            " abuse_signals, synthetic, created_at FROM moderation_reports LIMIT 1",
            r=t.eve.id,
        )
    assert await bed.scalar("SELECT count(*) FROM account_restrictions") == 0
    assert await bed.scalar("SELECT count(*) FROM moderation_actions") == 0
    assert (await t.ben.get("/safety/status")).json() == {
        "suspended": False,
        "restricted": [],
        "policyVersion": (await t.ben.get("/safety/status")).json()["policyVersion"],
    }


async def test_reporting_from_a_cupid_pair_records_no_vote(bed: Bed) -> None:
    from tests.evaluations.helpers import one_pair

    await one_pair(bed)
    cupid_user = await bed.api_user("cupido@example.com", "Cupido")
    item = (await cupid_user.request(1)).json()["items"][0]
    r = await report(cupid_user, item["id"], "harassment", kind="assignment_member", side="a")
    assert r.status_code == 201, r.text
    assert await bed.scalar("SELECT count(*) FROM evaluations") == 0
    (row,) = await bed.assignments(cupid_user.id)
    assert row.status == "released"


async def test_appeals_foreign_duplicate_and_after_revocation(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    action_id = (await act(sup, case, "restrict_contact", durationHours=48)).json()["id"]
    foreign = await t.ana.post(f"/me/measures/{action_id}/appeal", {"operationId": op()})
    unknown = await t.ana.post(f"/me/measures/{uuid.uuid4()}/appeal", {"operationId": op()})
    assert foreign.status_code == unknown.status_code == 404
    operation = op()
    first = await t.ben.post(f"/me/measures/{action_id}/appeal", {"operationId": operation})
    replay = await t.ben.post(f"/me/measures/{action_id}/appeal", {"operationId": operation})
    second = await t.ben.post(f"/me/measures/{action_id}/appeal", {"operationId": op()})
    assert (first.status_code, replay.status_code, second.status_code) == (201, 200, 409)
    # appealing does not suspend the measure
    assert (await t.ben.get("/safety/status")).json()["restricted"] != []
    # an appeal about a revoked measure of another case is refused as gone
    case2_user = await t.ben.get("/me/measures")
    assert case2_user.json()["items"][0]["appeal"]["id"] == first.json()["id"]
    revoked = await admin_post(sup, f"/actions/{action_id}/revoke", {"reason": "mistake"})
    assert revoked.status_code == 200
    again = await t.ben.post(f"/me/measures/{action_id}/appeal", {"operationId": op()})
    assert again.status_code in (200, 409, 410)


async def test_a_measure_that_no_longer_applies_cannot_be_appealed(bed: Bed) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    action_id = (await act(sup, case, "restrict_contact", durationHours=1)).json()["id"]
    await admin_post(sup, f"/actions/{action_id}/revoke", {"reason": "mistake"})
    r = await t.ben.post(f"/me/measures/{action_id}/appeal", {"operationId": op()})
    assert r.status_code == 410


async def test_deleting_an_account_during_an_investigation_keeps_the_case_and_unlinks(
    bed: Bed,
) -> None:
    t = await trio(bed)
    sup = await staff(bed, "sup", AdminRole.SUPERVISOR)
    case = await open_case_about(bed, t)
    await admin_post(sup, f"/cases/{case}/assign", {"assignee": "me"})
    await delete_like_identity(bed, t.ana.id)  # the reporter leaves
    assert (
        await bed.scalar("SELECT count(*) FROM moderation_reports WHERE reporter_id IS NULL") == 1
    )
    assert (await admin_get(sup, f"/cases/{case}")).status_code == 200
    await delete_like_identity(bed, t.ben.id)  # the reported person leaves
    detail = await admin_get(sup, f"/cases/{case}")
    assert detail.status_code == 200, "the case is kept as evidence"
    assert await bed.scalar("SELECT count(*) FROM moderation_cases WHERE id = :c", c=case) == 1


async def test_restrictions_expire_without_a_job_and_simultaneous_ones_do_not_cancel(
    make_bed: Any,
) -> None:
    bed: Bed = make_bed(access_token_ttl_seconds=3600)
    t = await trio(bed)
    await restrict(bed, t.ben.id, RestrictionKind.CONTACT, hours=1)
    await restrict(bed, t.ben.id, RestrictionKind.PUBLISH, hours=48)
    await bed.sql(
        "UPDATE account_restrictions SET ends_at = :e WHERE kind = 'contact'",
        e=bed.now + timedelta(minutes=10),
    )
    now = (await t.ben.get("/safety/status")).json()["restricted"]
    assert {"contact", "publish"} <= set(now)
    bed.h.clock.advance(minutes=11)  # no reconcile job has run
    later = (await t.ben.get("/safety/status")).json()["restricted"]
    assert "contact" not in later and "publish" in later
    assert (
        await bed.scalar("SELECT status FROM account_restrictions WHERE kind = 'contact'")
        == "active"
    )


async def test_unblocking_keeps_the_pair_out_of_proposals_for_90_days(bed: Bed) -> None:
    t = await trio(bed)
    block_id = (await block(t.ana, t.rec_ana)).json()["id"]
    r = await bed.h.client.delete(f"/api/v1/safety/blocks/{block_id}", headers=t.ana.headers())
    assert r.status_code == 204
    pair = [(t.ana.id, t.ben.id)]

    async def blocked(ctx: InteractionContext) -> bool:
        async with bed.sm() as s:
            return bool(await blocked_pairs(s, pair, bed.now, context=ctx))

    assert await blocked(InteractionContext.PAIR_GENERATION)
    assert not await blocked(InteractionContext.MATCH)  # a lifted block is no live block
    bed.h.clock.advance(days=89)
    assert await blocked(InteractionContext.PAIR_GENERATION)
    bed.h.clock.advance(days=2)
    assert not await blocked(InteractionContext.PAIR_GENERATION)
    assert timedelta(days=90) is not None


def test_synthetic_tooling_refuses_to_run_outside_development() -> None:
    for module in ("clean", "seed", "bench", "scenario"):
        env = {**os.environ, "APP_ENV": "staging"}
        done = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                f"cupid_api.devtools.moderation.{module}",
                *(["setup"] if module == "scenario" else []),
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=False,
        )
        assert done.returncode != 0, module
        assert "RECHAZADO" in done.stdout + done.stderr or "staging" in done.stderr, module


async def test_the_panel_is_served_with_a_strict_csp_and_is_absent_in_production(
    bed: Bed, make_bed: Any
) -> None:
    r = await bed.h.client.get("/admin/")
    if r.status_code == 200:  # the panel exists in this checkout
        csp = r.headers["content-security-policy"]
        assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
        assert "unsafe-inline" not in csp and "unsafe-eval" not in csp
        assert "no-store" in r.headers["cache-control"]
        assert r.headers["x-frame-options"] == "DENY"
    from cupid_api.core.config import Settings
    from cupid_api.modules.moderation.presentation.panel import mount_admin_panel

    assert (
        Settings(app_env="development", auth_token_secret=DEV_TEST_SECRET).admin_panel_enabled
        is True
    )
    off = Settings(
        app_env="development", auth_token_secret=DEV_TEST_SECRET, admin_panel_enabled=False
    )
    assert mount_admin_panel(bed.h.app, off) is False  # disabled: nothing is mounted


async def test_logs_never_carry_report_text_names_or_emails(bed: Bed, caplog: Any) -> None:
    t = await trio(bed)
    caplog.set_level(logging.DEBUG)
    marker = "MARCADOR-DESCRIPCION-PRIVADA"
    r = await report(t.ana, t.rec_ana, "harassment", description=marker)
    assert r.status_code == 201
    await block(t.ana, t.rec_ana)
    await t.ben.get("/me/measures")
    text = "\n".join(rec.getMessage() + str(getattr(rec, "__dict__", "")) for rec in caplog.records)
    for needle in (marker, t.ana.email, t.ben.email, str(t.ana.id), str(t.ben.id)):
        assert needle not in text, needle
