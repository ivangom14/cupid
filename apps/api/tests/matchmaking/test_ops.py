"""Operations: CLI (generate/stats/reconcile/expire), background loop wiring, configuration."""

import argparse
import asyncio
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from cupid_api.core.config import Settings
from cupid_api.modules.matchmaking import cli
from cupid_api.modules.matchmaking.application.queries import collect_stats
from cupid_api.modules.matchmaking.bootstrap import build_context, matchmaking_lifespan
from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG
from tests.matchmaking.helpers import Bed
from tests.settings_helpers import DEV_TEST_SECRET

pytestmark = pytest.mark.db


async def _cli(
    bed: Bed, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], *argv: str
) -> str:
    monkeypatch.setattr(cli, "get_settings", lambda: bed.h.app.state.settings)
    capsys.readouterr()
    command, *rest = argv
    await cli._run(
        argparse.Namespace(
            command=command,
            max_seeds=int(rest[0]) if rest and rest[0].isdigit() else None,
            json="--json" in rest,
        )
    )
    return capsys.readouterr().out


async def _population(bed: Bed) -> None:
    for i in range(3):
        await bed.person(f"W{i}", born=date(1992, 1, 1 + i))
        await bed.person(f"M{i}", gender="man", genders=("woman",), born=date(1991, 1, 1 + i))


async def test_cli_generate_stats_reconcile_expire(
    bed: Bed, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    await _population(bed)
    out = await _cli(bed, monkeypatch, capsys, "generate", "10")
    assert out.startswith("generate: ")
    counts = json.loads(out.split(": ", 1)[1])
    assert counts["seeds"] > 0 and counts["pairsCreated"] > 0 and counts["errors"] == 0
    out = await _cli(bed, monkeypatch, capsys, "stats", "--json")
    stats = json.loads(out)
    assert stats["candidates"] == 6 and stats["pairsByStatus"] == {
        "active": stats["pairsByStatus"]["active"]
    }
    assert stats["candidatesWithoutActivePairs"] == 0 and "exposure" in stats
    plain = await _cli(bed, monkeypatch, capsys, "stats")
    assert "candidates: 6" in plain
    missing = await bed.person("Falta", index=False)
    out = await _cli(bed, monkeypatch, capsys, "reconcile")
    assert json.loads(out.split(": ", 1)[1])["errors"] == 0
    assert (
        await bed.scalar(
            "SELECT count(*) FROM matchmaking_candidates WHERE account_id = :a", a=missing
        )
        == 1
    )
    out = await _cli(bed, monkeypatch, capsys, "expire")
    assert out.strip() == 'expire: {"expired": 0}'


async def test_stats_never_contain_personal_data(bed: Bed) -> None:
    await _population(bed)
    await bed.generate()
    async with bed.sm() as s:
        stats = await collect_stats(s)
    text = json.dumps(stats)
    assert "@" not in text and not any(str(i) in text for i in bed.people.values())


async def test_expire_cli_closes_overdue_assignments(
    bed: Bed, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    await _population(bed)
    await bed.generate()
    cupid = await bed.person("Cupido", seeking=False, index=False, genders=())
    await bed.assign(cupid, 2)
    bed.h.clock.advance(minutes=31)
    out = await _cli(bed, monkeypatch, capsys, "expire")
    assert out.strip() == 'expire: {"expired": 2}'
    assert {r.status for r in await bed.assignments(cupid)} == {"expired"}


async def test_the_background_loop_generates_and_can_be_disabled(make_bed: Any) -> None:
    bed: Bed = make_bed(
        app_env="development",
        auth_token_secret=DEV_TEST_SECRET,
        matchmaking_generation_interval_seconds=1,
    )
    await _population(bed)
    assert await bed.pair_rows() == []
    async with matchmaking_lifespan(bed.h.app):
        for _ in range(60):
            await asyncio.sleep(0.2)
            if await bed.pair_rows():
                break
    assert await bed.pair_rows()
    off: Bed = make_bed(
        app_env="development",
        auth_token_secret=DEV_TEST_SECRET,
        matchmaking_generation_interval_seconds=0,
    )
    await off.sql("TRUNCATE accounts CASCADE")
    await _population(off)
    async with matchmaking_lifespan(off.h.app):
        await asyncio.sleep(0.3)
    assert await off.pair_rows() == []
    # In tests (APP_ENV=test) the loop never starts, whatever the interval says.
    quiet: Bed = make_bed(matchmaking_generation_interval_seconds=1)
    async with matchmaking_lifespan(quiet.h.app):
        await asyncio.sleep(0.1)


def test_engine_configuration_file_is_validated(tmp_path: Path) -> None:
    good = tmp_path / "engine.json"
    good.write_text(json.dumps({"version": "mm-test", "pairs_per_seed": 3}), encoding="utf-8")
    base = {"app_env": "test"}
    ctx = build_context(Settings(**base, matchmaking_config_path=good))  # type: ignore[arg-type]
    assert ctx.config.version == "mm-test" and ctx.config.pairs_per_seed == 3
    assert build_context(Settings(**base)).config == DEFAULT_CONFIG  # type: ignore[arg-type]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"surprise": 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="desconocidas"):
        build_context(Settings(**base, matchmaking_config_path=bad))  # type: ignore[arg-type]


def test_defaults_match_the_contract() -> None:
    settings = Settings(app_env="test")
    assert settings.matchmaking_generation_interval_seconds == 60
    assert settings.matchmaking_config_path is None
    assert not hasattr(settings, "preview_navigation")  # retired in Phase 6


def _deployed() -> dict[str, Any]:
    return {
        "database_url": "postgresql+psycopg://u:a-strong-password-1@db/x",
        "auth_token_secret": "s" * 40,
        "email_backend": "smtp",
        "smtp_starttls": True,
        "password_hash_memory_cost_kib": 65536,
        "media_root": "/var/lib/cupii",
    }


async def test_assignment_media_key_differs_from_the_profile_media_key() -> None:
    settings = Settings(app_env="test")
    assert settings.assignment_media_signing_key() != settings.media_signing_key()
    assert len(settings.assignment_media_signing_key()) == 32
