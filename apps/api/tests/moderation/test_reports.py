"""Reports (ADR 0022 §2, §3, §11): validity, uniform 404, idempotency, limits, privacy."""

import asyncio
import uuid
from typing import Any

import sqlalchemy as sa

from cupid_api.modules.safety.domain.vocabulary import TargetKind
from tests.moderation.conftest import World

R = "/api/v1/reports"


async def _rows(world: World, sql: str, **params: Any) -> list[Any]:
    async with world.h.app.state.sessionmaker() as s:
        return list((await s.execute(sa.text(sql), params)).all())


async def test_valid_report_returns_receipt_and_creates_one_case(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    r = await world.report(ana, ben, "harassment", description="  texto de prueba  ")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "received" and set(body) == {"id", "status", "createdAt"}
    rows = await _rows(world, "SELECT description, abuse_signals, case_id FROM moderation_reports")
    assert rows[0].description == "texto de prueba"
    assert len(await _rows(world, "SELECT 1 FROM moderation_cases")) == 1


async def test_categories_endpoint_hides_priorities(world: World) -> None:
    ana = await world.user("ana")
    r = await ana.get(f"{R}/categories")
    assert r.status_code == 200
    items = {c["id"]: c for c in r.json()}
    assert "underage" in items and "priority" not in items["underage"]
    assert items["inappropriate_photos"]["targets"] == ["photo"]


async def test_unknown_foreign_or_old_handles_answer_the_same_404(world: World) -> None:
    ana, ben, cai = await world.user("ana"), await world.user("ben"), await world.user("cai")
    foreign = world.target(cai, ben)  # a handle that belongs to somebody else
    answers = []
    for target in (
        foreign,
        {"kind": "recommendation", "id": str(uuid.uuid4())},
        {"kind": "message", "id": str(uuid.uuid4())},  # reserved for Phase 9
    ):
        r = await ana.post(
            R, {"target": target, "category": "other", "operationId": str(uuid.uuid4())}
        )
        answers.append((r.status_code, r.json()["code"]))
    assert answers == [(404, "target_not_found")] * 3


async def test_cannot_report_yourself(world: World) -> None:
    ana = await world.user("ana")
    r = await world.report(ana, ana)
    assert r.status_code == 404


async def test_invalid_category_for_target_and_long_description(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    r = await world.report(ana, ben, "inappropriate_photos")  # photo-only category on a person
    assert r.status_code == 422 and r.json()["code"] == "invalid_report_category"
    r = await world.report(ana, ben, "harassment", description="x" * 1001)
    assert r.status_code == 422
    r = await world.report(ana, ben, "nonsense")
    assert r.status_code == 422


async def test_operation_id_replay_and_24h_duplicate(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    target = world.target(ana, ben)
    op = uuid.uuid4()
    body = {"target": target, "category": "spam", "operationId": str(op)}
    first = await ana.post(R, body)
    replay = await ana.post(R, body)
    assert (first.status_code, replay.status_code) == (201, 200)
    assert first.json()["id"] == replay.json()["id"]
    again = await ana.post(R, {**body, "operationId": str(uuid.uuid4())})  # same person+category
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert len(await _rows(world, "SELECT 1 FROM moderation_reports")) == 1
    await _rows_exec(
        world, "UPDATE moderation_reports SET created_at = created_at - interval '25 hours'"
    )
    later = await ana.post(R, {**body, "operationId": str(uuid.uuid4())})
    assert later.status_code == 201 and later.json()["id"] != first.json()["id"]


async def _rows_exec(world: World, sql: str) -> None:
    async with world.h.app.state.sessionmaker() as s:
        await s.execute(sa.text(sql))
        await s.commit()


async def test_per_minute_and_per_day_limits(world: World) -> None:
    ana = await world.user("ana")
    codes = []
    for i in range(7):
        ben = await world.user(f"p{i}")
        codes.append((await world.report(ana, ben, "spam")).status_code)
    assert codes[:5] == [201] * 5 and codes[5] == 429
    # the daily cap also applies once the minute passes; critical categories have their own cap
    world.h.clock.advance(seconds=61)
    crit = await world.report(ana, await world.user("p1"), "threats")
    assert crit.status_code == 201


async def test_reported_person_learns_nothing(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    assert (await world.report(ana, ben, "harassment", description="privado")).status_code == 201
    assert (await ben.get(f"{R}")).json()["items"] == []
    measures = (await ben.get("/api/v1/me/measures")).json()
    assert measures == {"items": [], "removedFields": [], "hiddenPhotos": []}
    mine = (await ana.get(R)).json()["items"][0]
    assert set(mine) == {"id", "category", "targetKind", "status", "createdAt"}
    assert mine["status"] == "received"


async def test_report_never_records_a_vote(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    await world.report(ana, ben, "scam")
    tables = await _rows(
        world,
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'evaluation_votes'",
    )
    if tables[0][0]:
        assert (await _rows(world, "SELECT 1 FROM evaluation_votes")) == []


async def test_cupid_pair_report_leaves_the_pair_without_vote(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    r = await world.report(ana, ben, "fake_profile", kind=TargetKind.ASSIGNMENT_MEMBER)
    assert r.status_code == 201
    assert len(world.resolver.released) == 1  # safety exit (no vote)


async def test_concurrent_reports_attach_to_one_case(world: World) -> None:
    ben = await world.user("ben")
    reporters = [await world.user(f"r{i}") for i in range(6)]
    results = await asyncio.gather(*(world.report(r, ben, "scam") for r in reporters))
    assert [x.status_code for x in results] == [201] * 6
    rows = await _rows(world, "SELECT report_count FROM moderation_cases")
    assert len(rows) == 1 and rows[0].report_count == 6


async def test_families_group_separately_and_priority_never_lowers(world: World) -> None:
    ana, cai, ben = await world.user("ana"), await world.user("cai"), await world.user("ben")
    await world.report(ana, ben, "spam")  # family fraud, priority 3
    await world.report(cai, ben, "scam")  # same family fraud, priority 1 → case priority 1
    await world.report(ana, ben, "threats")  # other family → other case, priority 0
    rows = await _rows(
        world, "SELECT family, priority, report_count FROM moderation_cases ORDER BY family"
    )
    assert [(r.family, r.priority, r.report_count) for r in rows] == [
        ("fraud", 1, 2),
        ("violence", 0, 1),
    ]


async def test_underage_cases_are_restricted(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    await world.report(ana, ben, "underage")
    rows = await _rows(world, "SELECT restricted, priority FROM moderation_cases")
    assert rows[0].restricted is True and rows[0].priority == 0


async def test_abuse_signals_are_recorded_but_do_not_block(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    await world.report(ben, ana, "harassment")  # ben reported ana first
    r = await world.report(ana, ben, "harassment")  # retaliation signal, still accepted
    assert r.status_code == 201
    rows = await _rows(
        world,
        "SELECT abuse_signals FROM moderation_reports WHERE abuse_signals @> '[\"retaliation\"]'",
    )
    assert len(rows) == 1 and "new_account" in rows[0].abuse_signals


async def test_requires_authentication(world: World) -> None:
    r = await world.h.post(R, {"target": {"kind": "match", "id": str(uuid.uuid4())}})
    assert r.status_code == 401
