"""A-02: server-side limits on every pooled connection; guards stay alive."""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from cupid_api.core.db import create_engine, create_sessionmaker, set_local_timeouts
from cupid_api.core.jobs import JOB_LOCK_NAMESPACE, single_runner
from cupid_api.modules.connections.application import generation as connections_generation
from cupid_api.modules.matchmaking.application import generation as matchmaking_generation
from tests.identity.conftest import make_settings

pytestmark = pytest.mark.db

MakeEngine = Callable[..., AsyncEngine]


@pytest.fixture
async def make_engine() -> AsyncIterator[MakeEngine]:
    engines: list[AsyncEngine] = []

    def factory(**overrides: Any) -> AsyncEngine:
        engines.append(create_engine(make_settings(**overrides)))
        return engines[-1]

    yield factory
    for engine in engines:
        await engine.dispose()


async def _show(engine: AsyncEngine, name: str) -> str:
    async with engine.connect() as conn:
        return str((await conn.execute(sa.text(f"SHOW {name}"))).scalar_one())


async def test_default_limits_are_applied(make_engine: MakeEngine) -> None:
    engine = make_engine()
    assert await _show(engine, "statement_timeout") == "30s"
    assert await _show(engine, "lock_timeout") == "10s"
    assert await _show(engine, "idle_in_transaction_session_timeout") == "1min"


async def test_zero_leaves_the_server_default(make_engine: MakeEngine) -> None:
    default = await _show(
        make_engine(
            db_statement_timeout_ms=0, db_lock_timeout_ms=0, db_idle_in_transaction_timeout_ms=0
        ),
        "statement_timeout",
    )
    assert default == "0"


async def test_slow_statement_is_cancelled(make_engine: MakeEngine) -> None:
    engine = make_engine(db_statement_timeout_ms=200)
    with pytest.raises(DBAPIError, match="statement timeout"):
        async with engine.connect() as conn:
            await conn.execute(sa.text("SELECT pg_sleep(2)"))


async def test_set_local_only_lasts_for_the_transaction(make_engine: MakeEngine) -> None:
    sessionmaker = create_sessionmaker(make_engine(db_statement_timeout_ms=200))
    async with sessionmaker() as session:
        await set_local_timeouts(session, statement_ms=5000)
        await session.execute(sa.text("SELECT pg_sleep(0.4)"))
        await session.commit()
        assert await session.scalar(sa.text("SHOW statement_timeout")) == "200ms"


async def test_idle_guard_of_a_job_is_not_killed(make_engine: MakeEngine) -> None:
    sessionmaker = create_sessionmaker(make_engine(db_idle_in_transaction_timeout_ms=200))
    async with single_runner(sessionmaker, 99) as guard:
        assert guard is not None
        await asyncio.sleep(0.6)
        async with single_runner(sessionmaker, 99) as second:
            assert second is None  # the lock is still held
        assert await guard.scalar(sa.text("SELECT 1")) == 1
    async with single_runner(sessionmaker, 99) as again:
        assert again is not None
    assert JOB_LOCK_NAMESPACE == 50_013


@pytest.mark.parametrize(
    ("module", "lock_sql"),
    [
        (matchmaking_generation, "SELECT pg_try_advisory_xact_lock(50001, 1)"),
        (
            connections_generation,
            "SELECT pg_try_advisory_xact_lock("
            f"{connections_generation.GENERATION_LOCK_NAMESPACE}, 0)",
        ),
    ],
)
async def test_generator_guard_survives_a_long_pass(
    make_engine: MakeEngine, monkeypatch: pytest.MonkeyPatch, module: Any, lock_sql: str
) -> None:
    sessionmaker = create_sessionmaker(make_engine(db_idle_in_transaction_timeout_ms=200))
    seen: list[bool] = []

    async def slow(*_args: Any, **_kwargs: Any) -> Any:
        await asyncio.sleep(0.6)
        async with sessionmaker() as other:
            seen.append(bool(await other.scalar(sa.text(lock_sql))))
            await other.rollback()
        raise LookupError("stop here")

    if module is matchmaking_generation:
        monkeypatch.setattr(module, "pick_seeds", slow)
    else:
        monkeypatch.setattr(module, "supported_pairs", slow)

    from datetime import UTC, datetime
    from types import SimpleNamespace

    ctx: Any = SimpleNamespace(
        config=SimpleNamespace(seeds_per_run=1), policy=SimpleNamespace(generation_batch=1)
    )
    kwargs: dict[str, Any] = {"reconcile": False} if module is matchmaking_generation else {}
    with pytest.raises(LookupError):
        await module.run_generation(sessionmaker, ctx, datetime.now(UTC), **kwargs)
    assert seen == [False]  # the other transaction could not take the generator lock
