"""Heartbeats of the background loops, `/health/ready` and type-only failure logs (B-05)."""

import asyncio
import logging
import re
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from cupid_api.core.jobs import JobRegistry, jobs_of, periodic_job
from cupid_api.main import create_app
from cupid_api.modules.matchmaking import bootstrap as matchmaking_bootstrap
from tests.identity.conftest import make_settings

SRC = Path(__file__).resolve().parents[2] / "src" / "cupid_api"
SECRET = "Failing row contains (secret-gender)"


def test_states() -> None:
    job = JobRegistry().register("x", 60)
    start = job.registered_at
    assert job.state(start) == "ok"
    assert job.state(start + timedelta(minutes=6)) == "stale"
    with job.run():
        pass
    assert job.last_success is not None and job.consecutive_failures == 0
    for i in range(3):
        with pytest.raises(ValueError), job.run():
            raise ValueError(SECRET)
        assert job.state(job.last_success) == ("failing" if i == 2 else "ok")
    assert job.last_error_type == "ValueError" and SECRET not in repr(job)
    with job.run():
        pass
    assert job.state(job.last_success) == "ok" and job.last_error_type is None


def test_long_interval_raises_the_stale_threshold() -> None:
    job = JobRegistry().register("x", 3600)
    assert job.state(job.registered_at + timedelta(hours=2)) == "ok"
    assert job.state(job.registered_at + timedelta(hours=4)) == "stale"


@pytest.mark.db
async def test_readiness_reports_jobs_without_failing() -> None:
    app = create_app(make_settings())
    job = jobs_of(app).register("broken", 1)
    for _ in range(3):
        with pytest.raises(RuntimeError), job.run():
            raise RuntimeError(SECRET)
    jobs_of(app).register("fine", 1)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health/ready")
    await app.state.engine.dispose()
    assert response.status_code == 200
    assert response.json()["jobs"] == {"broken": "failing", "fine": "ok"}
    assert SECRET not in response.text


def _app(app_env: str) -> FastAPI:
    app = FastAPI()
    app.state.settings = SimpleNamespace(app_env=app_env)
    return app


async def test_periodic_job_records_and_logs_only_the_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = _app("development")
    calls = 0

    async def tick() -> None:
        nonlocal calls
        calls += 1
        raise ValueError(SECRET)

    logger = logging.getLogger("cupid_api.test_job")
    async with periodic_job(app, "t", 0.01, tick, logger):
        while calls < 3:  # noqa: ASYNC110
            await asyncio.sleep(0.01)
    assert app.state.jobs.statuses() == {"t": "failing"}
    records = [r for r in caplog.records if r.name == logger.name]
    assert records and all(r.exc_info is None for r in records)
    assert records[0].__dict__["error_type"] == "ValueError"
    assert SECRET not in caplog.text


@pytest.mark.parametrize(("app_env", "interval"), [("test", 1), ("development", 0)])
async def test_periodic_job_disabled(app_env: str, interval: int) -> None:
    app = _app(app_env)

    async def tick() -> None:  # pragma: no cover - never runs
        raise AssertionError

    async with periodic_job(
        app, "t", interval, tick, logging.getLogger("x"), first_delay_seconds=0
    ):
        await asyncio.sleep(0.02)
    assert not hasattr(app.state, "jobs")


async def test_module_loop_failure_is_recorded_and_sanitised(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    app = _app("development")
    app.state.matchmaking = SimpleNamespace(
        settings=SimpleNamespace(matchmaking_generation_interval_seconds=0.01),
        now=lambda: None,
    )
    app.state.sessionmaker = None

    async def boom(*_args: Any) -> None:
        raise ValueError(SECRET)

    monkeypatch.setattr(matchmaking_bootstrap, "run_generation", boom)
    task = asyncio.create_task(matchmaking_bootstrap._loop(app))
    try:
        async with asyncio.timeout(5):
            while jobs_of(app).statuses().get("matchmaking") != "failing":  # noqa: ASYNC110
                await asyncio.sleep(0.01)
    finally:
        task.cancel()
    assert SECRET not in caplog.text
    assert all(r.exc_info is None for r in caplog.records)


def test_loops_never_log_tracebacks() -> None:
    """B-05: the text of a database error may carry row data."""
    files = [
        SRC / "core" / "jobs.py",
        *(
            SRC / "modules" / m / "bootstrap.py"
            for m in (
                "matchmaking",
                "connections",
                "evaluations",
                "photos",
                "reputation",
                "notifications",
            )
        ),
        SRC / "modules" / "matchmaking" / "application" / "generation.py",
        SRC / "modules" / "connections" / "application" / "generation.py",
        SRC / "modules" / "chat" / "realtime" / "install.py",
    ]
    for path in files:
        code = re.sub(r'""".*?"""', "", path.read_text(), flags=re.S)
        assert "logger.exception(" not in code and "exc_info=" not in code, path
