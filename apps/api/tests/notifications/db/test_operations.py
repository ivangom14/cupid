"""Chores, operator actions, CLI, lifespan guards and the migration."""

from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.core.config import Settings
from cupid_api.modules.notifications import cli
from cupid_api.modules.notifications.application import operator, runner
from cupid_api.modules.notifications.application.maintenance import maintain
from tests.identity.conftest import TEST_DB, make_settings
from tests.matchmaking.helpers import Bed
from tests.notifications.db.helpers import (
    deliveries,
    devices,
    do_dispatch,
    do_process,
    events,
    fake,
    nctx,
    notes,
    queue_job,
    register,
    token,
    user,
)

pytestmark = pytest.mark.db

API_ROOT = Path(__file__).resolve().parents[3]


async def test_maintenance_signs_out_stales_and_purges(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    await queue_job(bed, ana.id, "account.new_login")
    await queue_job(bed, ana.id, "reputation.level_up", "level:x:3", params={"name": "x"})
    await queue_job(bed, ana.id, "reward.revoked")
    await do_process(bed)
    await do_dispatch(bed)
    await bed.sql("UPDATE auth_sessions SET revoked_at = now(), revoked_reason = 'logout'")
    out = await maintain(bed.sm, nctx(bed), bed.now)
    assert out["signedOut"] == 1
    bed.h.clock.advance(days=200)
    out = await maintain(bed.sm, nctx(bed), bed.now)
    assert out["devices"] == 1 and await devices(bed) == [] and await deliveries(bed) == []
    assert {n.kind for n in await notes(bed)} == {"account.new_login"}  # 365 days for account
    assert [e.kind for e in await events(bed)] == ["reputation.level_up"]  # lifetime dedupe kept


async def test_a_session_idle_past_the_limit_stops_receiving(bed: Bed) -> None:
    """C-03: an abandoned session can no longer refresh, so its device is signed out."""
    ana = await user(bed, "ana")
    await register(ana, "a")
    idle = nctx(bed).settings.refresh_idle_days
    await bed.sql(
        "UPDATE auth_sessions SET last_seen_at = :t",
        t=bed.now - timedelta(days=idle, minutes=1),
    )
    out = await maintain(bed.sm, nctx(bed), bed.now)
    assert out["signedOut"] == 1
    assert [d.status for d in await devices(bed)] == ["signed_out"]


async def test_run_once_and_operator_retry(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    fake(bed).outcomes[token("a")] = "permanent"
    await queue_job(bed, ana.id, "account.new_login")
    counts = await runner.run_once(bed.sm, nctx(bed), bed.now)  # critical: sent at once
    assert counts["push.failed"] == 1
    async with bed.sm() as s:
        assert await operator.failures(s, bed.now) == {"MessageTooBig": 1}
        assert await operator.retry_deliveries(s, bed.now, confirm=False) == 1
        assert await operator.retry_deliveries(s, bed.now, confirm=True) == 1
        assert await operator.retry_events(s, bed.now, confirm=True) == 0
        await s.commit()
    fake(bed).outcomes.clear()
    assert (await do_dispatch(bed))["sent"] == 1
    async with bed.sm() as s:  # what the provider took is never resent
        assert await operator.retry_deliveries(s, bed.now, confirm=True) == 0


def test_cli_dry_run_and_stats(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = make_settings()
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    for args in (["stats", "--json"], ["failures"], ["retry", "--events"], ["purge"], ["process"]):
        assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "requeued" in out and "PushToken" not in out


@pytest.mark.parametrize(
    "overrides",
    [
        {"app_env": "development", "push_provider": "fake"},
        {
            "app_env": "staging",
            "push_provider": "expo",
            "auth_token_secret": SecretStr("s" * 48),
        },
    ],
)
def test_push_guards(overrides: dict) -> None:  # type: ignore[type-arg]
    with pytest.raises(ValueError, match=r"push_provider|EXPO_ACCESS_TOKEN"):
        Settings(database_url=SecretStr(TEST_DB), **overrides)


async def _fetch(statement: str) -> list:  # type: ignore[type-arg]
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(statement))
        rows = list(result.all()) if result.returns_rows else []
    await engine.dispose()
    return rows


def _sync(statement: str) -> list:  # type: ignore[type-arg]
    import asyncio

    return asyncio.run(_fetch(statement))


def test_migration_keeps_older_data_and_starts_cursors_at_the_end() -> None:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = TEST_DB
    command.downgrade(cfg, "0011")
    try:
        _sync(
            "INSERT INTO accounts (id, email) VALUES"
            " ('11111111-1111-1111-1111-111111111111', 'mig@example.com')"
        )
        _sync("INSERT INTO security_events (account_id, event_type) VALUES (NULL, 'login')")
        command.upgrade(cfg, "head")
        assert _sync("SELECT count(*) FROM accounts")[0][0] == 1
        rows = {r.source: r for r in _sync("SELECT * FROM notification_cursors")}
        assert set(rows) == {
            "connection_events",
            "security_events",
            "reputation_ledger",
            "ranking",
            "chat",
            "moderation_actions",
            "moderation_appeals",
        }
        last = _sync("SELECT max(id) FROM security_events")[0][0]
        assert rows["security_events"].floor_position == last
        command.downgrade(cfg, "0011")
        assert _sync("SELECT to_regclass('notifications')")[0][0] is None
        assert _sync("SELECT count(*) FROM accounts")[0][0] == 1
    finally:
        command.upgrade(cfg, "head")
        _sync("TRUNCATE accounts CASCADE")
