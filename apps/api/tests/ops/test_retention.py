"""A-01: scheduled purges of identity, moderation and connections."""

from datetime import timedelta
from typing import Any

import pytest

from cupid_api.core.jobs import single_runner
from cupid_api.modules.connections.bootstrap import run_connections_retention
from cupid_api.modules.identity.retention import run_identity_retention
from cupid_api.modules.moderation.application import retention
from tests.moderation.conftest import World, make_case, sql

pytestmark = pytest.mark.db


async def _count(world: World, table: str, where: str = "true") -> int:
    return int((await sql(world, f"SELECT count(*) FROM {table} WHERE {where}"))[0][0])


async def test_identity_purge_runs_and_respects_the_single_runner(world: World) -> None:
    now = world.h.clock.now()
    sessionmaker = world.h.app.state.sessionmaker
    await sql(
        world,
        "INSERT INTO oidc_nonces (id, nonce_hash, expires_at) "
        "VALUES (gen_random_uuid(), sha256('x'), :at)",
        at=now - timedelta(days=3),
    )
    async with single_runner(sessionmaker, 1) as held:
        assert held is not None
        assert await run_identity_retention(sessionmaker, now) is None
    counts = await run_identity_retention(sessionmaker, now)
    assert counts is not None and counts["oidc_nonces"] == 1
    assert await _count(world, "oidc_nonces") == 0


async def test_moderation_purge_runs_both_steps(world: World) -> None:
    case = await make_case(world)
    await case.act(kind="warning")
    # Evidence gets its retention date when the case closes; set it directly here.
    await sql(
        world,
        "UPDATE moderation_evidence SET retention_until = :at",
        at=world.h.clock.now() + timedelta(days=180),
    )
    assert await _count(world, "moderation_evidence") >= 1
    later = world.h.clock.now() + timedelta(days=800)
    counts = await retention.run_retention(world.h.app.state.sessionmaker, later)
    assert counts["evidencePurged"] >= 1 and counts["auditPurged"] >= 1
    assert await _count(world, "moderation_evidence", "purged_at IS NULL") == 0


async def test_moderation_step_failure_does_not_stop_the_other(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    await make_case(world)

    async def boom(*_args: Any) -> dict[str, int]:
        raise LookupError

    monkeypatch.setattr(retention, "purge_evidence", boom)
    later = world.h.clock.now() + timedelta(days=800)
    before = await _count(world, "moderation_audit_log")
    assert before > 0
    with pytest.raises(LookupError):
        await retention.run_retention(world.h.app.state.sessionmaker, later)
    assert await _count(world, "moderation_audit_log") < before


async def test_connections_purge_removes_old_events_only(world: World) -> None:
    ctx = world.h.app.state.connections
    await sql(world, "DELETE FROM connection_events")
    for age in (90, 1):
        await sql(
            world,
            "INSERT INTO connection_events (kind, match_id, occurred_at) "
            "VALUES ('match_ended', gen_random_uuid(), :at)",
            at=ctx.now() - timedelta(days=age),
        )
    counts = await run_connections_retention(world.h.app.state.sessionmaker, ctx)
    assert counts is not None and counts["events"] == 1
    assert await _count(world, "connection_events") == 1
