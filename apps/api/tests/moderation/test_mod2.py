"""mod-2 categories, mandatory justification, first-review targets and the account view."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from cupid_api.modules.moderation.domain.categories import (
    CATEGORIES,
    CRITICAL_CATEGORIES,
    RESTRICTED_CATEGORIES,
)
from cupid_api.modules.moderation.domain.justification import clean_justification
from cupid_api.modules.moderation.domain.service_levels import service_level
from cupid_api.modules.moderation.domain.vocabulary import AdminRole, ReportCategory
from cupid_api.modules.safety.domain.vocabulary import TargetKind
from tests.moderation.conftest import JUSTIFICATION, A, World, make_case, sql

T0 = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def test_catalogue_mod_2() -> None:
    assert set(CATEGORIES) == set(ReportCategory)
    assert {c.value for c in RESTRICTED_CATEGORIES} == {
        "underage",
        "non_consensual_intimate",
        "child_sexual_exploitation",
    }
    assert {"extortion", "non_consensual_intimate", "child_sexual_exploitation"} <= {
        c.value for c in CRITICAL_CATEGORIES
    }
    assert CATEGORIES[ReportCategory.IMPERSONATION].priority == 1
    csae = CATEGORIES[ReportCategory.CHILD_SEXUAL_EXPLOITATION]
    assert csae.family == "minor" and TargetKind.PROFILE not in csae.targets
    assert {TargetKind.PHOTO, TargetKind.MESSAGE, TargetKind.CONVERSATION} <= csae.targets


@pytest.mark.parametrize(("priority", "hours"), [(0, 4), (1, 24), (2, 72), (3, 168)])
def test_first_review_targets(priority: int, hours: int) -> None:
    due = T0 + timedelta(hours=hours)
    at_due = service_level(priority, "open", T0, None, due)
    assert at_due.due_at == due and not at_due.overdue and at_due.age_hours == hours
    late = due + timedelta(seconds=1)
    assert service_level(priority, "open", T0, None, late).overdue
    assert not service_level(priority, "in_review", T0, T0, late).overdue  # already reviewed
    assert not service_level(priority, "closed", T0, None, late).overdue


def test_justification_cleaning() -> None:
    assert clean_justification("  motivo suficiente\x00\x07  ") == "motivo suficiente"
    for bad in (None, "", "corto", " \x00" * 20, "x" * 1001):
        assert clean_justification(bad) is None


async def test_the_app_catalogue_includes_the_new_categories(world: World) -> None:
    ana = await world.user("ana")
    ids = {c["id"] for c in (await ana.get("/api/v1/reports/categories")).json()}
    assert ids == {c.value for c in ReportCategory}


async def test_justification_is_required_and_never_audited_or_shown_to_the_person(
    world: World,
) -> None:
    case = await make_case(world)
    secret = "Texto interno que no debe salir"
    for bad in (None, "corto", "        \x00\x00\x00\x00\x00\x00        "):
        r = await case.act(kind="warning", justification=bad)
        assert r.status_code == 422, bad
    assert await sql(world, "SELECT 1 FROM moderation_actions") == []
    r = await case.act(kind="warning", justification=f"  {secret}  ")
    assert r.status_code == 201 and r.json()["justification"] == secret
    for invalid in (None, "corto"):
        r = await case.transition("resolved_actioned", resolutionJustification=invalid)
        assert r.status_code == 422, invalid
    r = await case.transition("resolved_actioned", resolutionJustification=f"{secret} (cierre)")
    assert r.status_code == 200, r.text
    detail = await case.detail()
    assert detail["resolutionJustification"] == f"{secret} (cierre)"
    assert detail["actions"][0]["justification"] == secret
    for table in ("moderation_audit_log", "moderation_case_events"):
        rows = await sql(world, f"SELECT * FROM {table}")
        assert secret not in json.dumps([dict(r._mapping) for r in rows], default=str), table
    after = await sql(world, "SELECT after FROM moderation_audit_log WHERE after IS NOT NULL")
    assert sum(1 for r in after if (r.after or {}).get("justificationProvided")) == 2
    assert secret not in (await case.subject.get("/api/v1/me/measures")).text


async def test_new_p0_categories_allow_the_preventive_measure(world: World) -> None:
    case = await make_case(world, "extortion")
    r = await case.act(
        kind="restrict_contact", durationHours=72, preventive=True, reasonCode="extortion"
    )
    assert r.status_code == 201, r.text
    assert await sql(world, "SELECT 1 FROM account_restrictions") != []


async def test_restricted_new_categories_are_invisible_to_moderators(world: World) -> None:
    case = await make_case(world, "non_consensual_intimate", assigned=False)
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    assert (await case.mod.get(f"{A}/cases/{case.id}")).status_code == 404
    assert (await case.mod.get(f"{A}/cases")).json()["items"] == []
    detail = (await sup.get(f"{A}/cases/{case.id}")).json()
    assert detail["case"]["restricted"] is True and detail["case"]["priority"] == 0


async def test_overdue_cases_are_marked_counted_and_filterable(world: World) -> None:
    urgent = await make_case(world, "threats", assigned=False)
    await world.report(urgent.reporter, await world.user("other"), "spam")
    world.h.clock.advance(hours=5)
    token = (await world.h.login(urgent.mod.email)).json()["tokens"]["accessToken"]
    items = (await world.h.get(f"{A}/cases", token=token)).json()["items"]
    by_category = {i["category"]: i for i in items}
    assert by_category["threats"]["overdue"] is True and by_category["threats"]["ageHours"] == 5
    assert by_category["spam"]["overdue"] is False and by_category["spam"]["dueAt"]
    late = (await world.h.get(f"{A}/cases?overdue=true", token=token)).json()["items"]
    assert [i["id"] for i in late] == [urgent.id]
    overview = (await world.h.get(f"{A}/overview", token=token)).json()
    assert overview["overdueByPriority"] == {"0": 1} and overview["slaPolicyVersion"] == "sla-1"
    await world.h.post(f"{A}/cases/{urgent.id}/assign", {"assignee": "me"}, token=token)
    overview = (await world.h.get(f"{A}/overview", token=token)).json()
    assert overview["overdueByPriority"] == {}


async def test_account_view_shows_counts_only_and_respects_restriction(world: World) -> None:
    case = await make_case(world)
    other = await world.user("other")
    await world.report(other, case.subject, "scam")
    await world.report(other, case.subject, "child_sexual_exploitation")  # restricted
    await world.report(case.subject, other, "spam")
    await sql(
        world,
        "INSERT INTO user_blocks (id, blocker_id, blocked_id, source, created_at, policy_version)"
        " VALUES (gen_random_uuid(), :a, :b, 'profile', now(), 'x'),"
        " (gen_random_uuid(), :b, :a, 'profile', now(), 'x'),"
        " (gen_random_uuid(), :c, :a, 'profile', now(), 'x')",
        a=case.subject.id,
        b=other.id,
        c=case.reporter.id,
    )
    body = (await case.mod.get(f"{A}/accounts/{case.subject.id}")).json()
    assert body["reportsReceivedByCategory"] == {"harassment": 1, "scam": 1}
    assert (body["reportsMade"], body["blocksMade"], body["blocksReceived"]) == (1, 1, 2)
    text = json.dumps(body)
    for person in (other, case.reporter):
        assert str(person.id) not in text and person.email not in text
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    full = (await sup.get(f"{A}/accounts/{case.subject.id}")).json()
    assert full["reportsReceivedByCategory"]["child_sexual_exploitation"] == 1
    assert JUSTIFICATION not in text


async def test_restricted_measures_are_not_listed_to_moderators(world: World) -> None:
    """Security review (Phase 15): the account view of a plain moderator must not reveal a
    measure taken on a restricted case (its category and photo would expose the case)."""
    case = await make_case(world, "non_consensual_intimate", assigned=False)
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    r = await sup.post(f"{A}/cases/{case.id}/assign", {"assignee": "me"})
    assert r.status_code == 200, r.text
    version = (await case.detail(sup))["case"]["version"]
    r = await sup.post(
        f"{A}/cases/{case.id}/actions",
        {
            "kind": "warning",
            "reasonCode": "non_consensual_intimate",
            "expectedVersion": version,
            "confirm": True,
            "justification": JUSTIFICATION,
        },
    )
    assert r.status_code == 201, r.text
    mod_view = (await case.mod.get(f"{A}/accounts/{case.subject.id}")).json()
    assert "non_consensual_intimate" not in json.dumps(mod_view)
    assert mod_view["measures"] == []
    sup_view = (await sup.get(f"{A}/accounts/{case.subject.id}")).json()
    assert [m["reasonCode"] for m in sup_view["measures"]] == ["non_consensual_intimate"]
