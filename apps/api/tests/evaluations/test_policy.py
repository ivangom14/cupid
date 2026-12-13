"""Policy registry and start-up checks (ADR 0017 §8)."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from cupid_api.core.config import Settings
from cupid_api.modules.evaluations.application.policy import PolicyConflictError, register_policy
from cupid_api.modules.evaluations.bootstrap import build_context, evaluations_lifespan
from cupid_api.modules.evaluations.domain.policy import PRESETS, load_policy
from cupid_api.modules.matchmaking.bootstrap import build_context as build_matchmaking
from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG
from tests.evaluations.helpers import ev_ctx
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


def test_the_engine_default_matches_the_default_policy() -> None:
    assert (
        DEFAULT_CONFIG.max_assignments_per_pair
        == PRESETS["default"].support.max_evaluations_per_cycle
    )


def test_the_policy_is_the_single_source_of_the_per_pair_cap(tmp_path: Path) -> None:
    matchmaking = build_matchmaking(Settings(app_env="test"))
    ok = build_context(Settings(app_env="test"), matchmaking)
    assert (
        ok.policy.support.max_evaluations_per_cycle == matchmaking.config.max_assignments_per_pair
    )
    # The small-community preset caps at 10 evaluations: the engine takes that value (no failure).
    small = Settings(app_env="test", evaluations_policy_preset="small-community")
    ctx = build_context(small, matchmaking)
    assert ctx.policy.preset == "small-community"
    assert matchmaking.config.max_assignments_per_pair == 10
    # A different value in the engine file is overridden by the policy as well.
    cfg = tmp_path / "engine.json"
    cfg.write_text('{"max_assignments_per_pair": 7}', encoding="utf-8")
    other = Settings(app_env="test", matchmaking_config_path=cfg)
    mm = build_matchmaking(other)
    assert mm.config.max_assignments_per_pair == 7
    build_context(other, mm)
    assert mm.config.max_assignments_per_pair == 15


def test_a_policy_file_overrides_the_preset_and_rejects_unknown_keys(tmp_path: Path) -> None:
    good = tmp_path / "policy.json"
    good.write_text('{"abuse": {"daily_cap": 50}}', encoding="utf-8")
    assert load_policy(good).abuse.daily_cap == 50
    bad = tmp_path / "bad.json"
    bad.write_text('{"abuse": {"daily_capp": 50}}', encoding="utf-8")
    with pytest.raises(ValueError, match="unknown"):
        load_policy(bad)


async def test_a_policy_is_registered_once_and_a_changed_content_stops_the_start_up(
    bed: Bed,
) -> None:
    ctx = ev_ctx(bed)
    first = await register_policy(bed.sm, ctx.policy, bed.now)
    assert sorted(first) == ["abu-1", "cyc-1", "sup-1"]
    assert await register_policy(bed.sm, ctx.policy, bed.now) == []  # same content: fine
    rows = await bed.sql(
        "SELECT version, kind, sha256, policy FROM evaluation_policies ORDER BY version"
    )
    assert [r.kind for r in rows] == ["abuse", "cycle", "support"]
    assert all(len(r.sha256) == 64 for r in rows)
    assert (
        await bed.scalar("SELECT count(*) FROM evaluation_audit WHERE action = 'policy_activated'")
        == 3
    )
    tampered = replace(ctx.policy, support=replace(ctx.policy.support, min_fits=4))  # same version!
    with pytest.raises(PolicyConflictError, match="sup-1"):
        await register_policy(bed.sm, tampered, bed.now)
    renamed = replace(tampered, support=replace(tampered.support, version="sup-2"))
    assert await register_policy(bed.sm, renamed, bed.now) == ["sup-2"]
    stored = await bed.scalar(
        "SELECT policy->>'min_fits' FROM evaluation_policies WHERE version = 'sup-1'"
    )
    assert stored == "3"  # the original content was never overwritten


async def test_the_lifespan_registers_the_policy_and_refuses_a_conflicting_one(bed: Bed) -> None:
    async with evaluations_lifespan(bed.h.app):
        pass
    assert await bed.scalar("SELECT count(*) FROM evaluation_policies") == 3
    ctx: Any = ev_ctx(bed)
    ctx.policy = replace(ctx.policy, abuse=replace(ctx.policy.abuse, daily_cap=7))
    with pytest.raises(PolicyConflictError):
        async with evaluations_lifespan(bed.h.app):
            pytest.fail("the start-up must stop")
