"""Audit trail (append-only, SHA-256 chain), retention, lifecycle and the CLI."""

import itertools
import json
import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest
from sqlalchemy.exc import DBAPIError

from cupid_api.core.config import get_settings
from cupid_api.modules.moderation import cli
from cupid_api.modules.moderation.application import audit, retention
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from cupid_api.modules.safety.domain.vocabulary import TargetKind
from tests.identity.conftest import TEST_DB
from tests.moderation.conftest import A, World, make_case, sql


async def _verify(world: World) -> audit.ChainReport:
    async with world.h.app.state.sessionmaker() as s:
        return await audit.verify_chain(s)


async def test_chain_verifies_and_links_entries(world: World) -> None:
    case = await make_case(world)
    await case.act(kind="warning")
    report = await _verify(world)
    assert report.ok and report.entries >= 4
    rows = await sql(
        world, "SELECT id, prev_hash, entry_hash FROM moderation_audit_log ORDER BY id"
    )
    assert rows[0].prev_hash is None
    for previous, current in itertools.pairwise(rows):
        assert current.prev_hash == previous.entry_hash


async def test_audit_log_is_append_only(world: World) -> None:
    await make_case(world)
    for statement in (
        "UPDATE moderation_audit_log SET reason = 'x'",
        "DELETE FROM moderation_audit_log",
    ):
        with pytest.raises(DBAPIError):
            await sql(world, statement)
    assert (await _verify(world)).ok


async def test_tampering_is_detected(world: World) -> None:
    case = await make_case(world)
    await case.act(kind="warning")
    # a superuser-level change (trigger disabled) is what the chain is there to reveal
    await sql(
        world, "ALTER TABLE moderation_audit_log DISABLE TRIGGER moderation_audit_log_append_only"
    )
    try:
        await sql(
            world,
            "UPDATE moderation_audit_log SET reason = 'tampered' WHERE id = (SELECT min(id) + 1 FROM moderation_audit_log)",
        )
        report = await _verify(world)
        assert not report.ok and report.first_bad_id is not None
    finally:
        await sql(
            world,
            "ALTER TABLE moderation_audit_log ENABLE TRIGGER moderation_audit_log_append_only",
        )


async def test_concurrent_appends_keep_one_chain(world: World) -> None:
    import asyncio

    async def one(i: int) -> None:
        async with world.h.app.state.sessionmaker() as s:
            await audit.append(
                s,
                now=world.h.clock.now(),
                action=f"test.{i}",
                resource_kind="test",
                actor_kind="system",
            )
            await s.commit()

    await asyncio.gather(*(one(i) for i in range(12)))
    report = await _verify(world)
    assert report.ok and report.entries == 12


async def test_audit_never_holds_secrets_or_free_text(world: World) -> None:
    case = await make_case(world)
    await case.mod.post(f"{A}/cases/{case.id}/notes", {"body": "secreto-interno-123"})
    await case.act(kind="warning")
    blob = json.dumps(
        [dict(r._mapping) for r in await sql(world, "SELECT * FROM moderation_audit_log")],
        default=str,
    )
    for forbidden in (
        "secreto-interno-123",
        case.reporter.email,
        case.subject.email,
        "password",
        "token",
    ):
        assert forbidden not in blob


async def test_audit_listing_filters_and_paginates(world: World) -> None:
    case = await make_case(world)
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    await case.act(kind="warning")
    page = (await sup.get(f"{A}/audit?limit=2")).json()
    assert len(page["items"]) == 2 and page["nextCursor"]
    nxt = (await sup.get(f"{A}/audit?limit=2&cursor={page['nextCursor']}")).json()
    assert nxt["items"][0]["id"] < page["items"][-1]["id"]
    only = (await sup.get(f"{A}/audit?resource=action")).json()["items"]
    assert only and all(i["resourceKind"] == "action" for i in only)
    assert (await sup.get(f"{A}/audit?actor={case.mod.id}")).status_code == 200


async def test_evidence_purge_wipes_content_and_releases_photo_holds(world: World) -> None:
    ana, ben = await world.user("ana"), await world.user("ben")
    await ben.photos.upload()
    handle = world.resolver.link(TargetKind.RECOMMENDATION, ana, ben)
    r = await ana.post(
        "/api/v1/reports",
        {
            "target": {"kind": "photo", "id": handle["id"], "via": "recommendation", "position": 0},
            "category": "unauthorized_photos",
            "description": "texto de prueba",
            "operationId": str(uuid.uuid4()),
        },
    )
    assert r.status_code == 201
    mod = await world.staff("mod", AdminRole.MODERATOR)
    case_id = (await mod.get(f"{A}/cases")).json()["items"][0]["id"]
    await mod.post(f"{A}/cases/{case_id}/assign", {"assignee": "me"})
    version = (await mod.get(f"{A}/cases/{case_id}")).json()["case"]["version"]
    await mod.post(
        f"{A}/cases/{case_id}/actions",
        {
            "kind": "no_violation",
            "reasonCode": "unauthorized_photos",
            "expectedVersion": version,
            "confirm": True,
            "justification": "Justificación interna de prueba",
        },
    )
    for to in ("resolved_no_violation", "closed"):
        v = (await mod.get(f"{A}/cases/{case_id}")).json()["case"]["version"]
        assert (
            await mod.post(
                f"{A}/cases/{case_id}/transition",
                {
                    "to": to,
                    "expectedVersion": v,
                    "resolutionJustification": "Justificación interna de prueba",
                },
            )
        ).status_code == 200
    async with world.h.app.state.sessionmaker() as s:
        assert (await retention.purge_evidence(s, world.h.clock.now()))["evidencePurged"] == 0
        await s.commit()
    later = world.h.clock.now() + timedelta(days=181)
    async with world.h.app.state.sessionmaker() as s:
        result = await retention.purge_evidence(s, later)
        await s.commit()
    assert result["evidencePurged"] >= 2 and result["photoHoldsReleased"] == 1
    assert result["descriptionsCleared"] == 1
    rows = await sql(world, "SELECT content, purged_at FROM moderation_evidence")
    assert all(r.content == {} and r.purged_at is not None for r in rows)
    assert (await sql(world, "SELECT moderation_hold_until FROM profile_photos"))[
        0
    ].moderation_hold_until is None
    # audit retention (2 years) only removes OLD entries and the chain stays verifiable
    async with world.h.app.state.sessionmaker() as s:
        assert (await retention.purge_audit(s, later))["auditPurged"] == 0
        assert (await retention.purge_audit(s, world.h.clock.now() + timedelta(days=800)))[
            "auditPurged"
        ] > 0
        await s.commit()
    assert (await _verify(world)).ok


async def test_reporter_deletion_unlinks_but_keeps_the_case(world: World) -> None:
    case = await make_case(world)
    r = await world.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=case.reporter.token,
    )
    assert r.status_code in (200, 202, 204), r.text
    rows = await sql(world, "SELECT reporter_id, description, case_id FROM moderation_reports")
    assert rows[0].reporter_id is None and rows[0].case_id is not None
    detail = await case.detail()
    assert detail["reports"][0]["reporter"].endswith("(cuenta eliminada)")


async def test_moderator_deletion_ends_the_grant(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    r = await world.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=mod.token,
    )
    assert r.status_code in (200, 202, 204), r.text
    assert (await sql(world, "SELECT revoked_at FROM admin_grants"))[0].revoked_at is not None


async def test_grants_have_no_api_and_need_an_active_account(world: World) -> None:
    from cupid_api.modules.moderation.application import grants

    async with world.h.app.state.sessionmaker() as s:
        with pytest.raises(ValueError, match="inactive"):
            await grants.grant(s, uuid.uuid4(), AdminRole.MODERATOR, world.h.clock.now())
    ana = await world.user("ana")
    async with world.h.app.state.sessionmaker() as s:
        assert await grants.grant(s, ana.id, AdminRole.MODERATOR, world.h.clock.now()) is True
        assert await grants.grant(s, ana.id, AdminRole.MODERATOR, world.h.clock.now()) is False
        await s.commit()
    rows = await sql(
        world, "SELECT actor_kind, after FROM moderation_audit_log WHERE action = 'grant.created'"
    )
    assert [(r.actor_kind, r.after) for r in rows] == [("cli", {"role": "moderator"})]


# ---------------------------------------------------------------- CLI
@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DATABASE_URL", TEST_DB)
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def test_cli_grant_list_revoke_and_verify(
    world: World, cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    import asyncio

    ana = await world.user("ana")
    loop = asyncio.get_running_loop()

    def run(*argv: str) -> int:
        return cli.main(list(argv))

    assert (
        await loop.run_in_executor(
            None, run, "grant", str(ana.id), "moderator", "--note", "alta de prueba"
        )
        == 0
    )
    assert (await ana.get(f"{A}/me")).status_code == 200
    capsys.readouterr()
    assert await loop.run_in_executor(None, run, "list") == 0
    out = capsys.readouterr().out
    assert str(ana.id) in out and "moderator" in out and "@" not in out
    assert await loop.run_in_executor(None, run, "audit-verify") == 0
    assert await loop.run_in_executor(None, run, "stats", "--json") == 0
    assert await loop.run_in_executor(None, run, "reconcile") == 0
    assert await loop.run_in_executor(None, run, "purge") == 0
    assert await loop.run_in_executor(None, run, "revoke", str(ana.id), "moderator") == 0
    assert (await ana.get(f"{A}/me")).status_code == 403  # revoked: the next request fails
    assert await loop.run_in_executor(None, run, "grant", str(uuid.uuid4()), "moderator") == 2
    rows = await sql(
        world, "SELECT actor_kind FROM moderation_audit_log WHERE action LIKE 'grant.%'"
    )
    assert {r.actor_kind for r in rows} == {"cli"}
