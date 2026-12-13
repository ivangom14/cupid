"""Versioned evaluation policy (Phase 6, contract §2; ADR 0017 §8): the ONE source of thresholds.

Defaults live here (presets); an optional JSON file (`EVALUATIONS_POLICY_FILE`) can override them.
Every activated version is recorded in `evaluation_policies` with its SHA-256 (auditable).
Implemented by subagent B; values fixed from the 6C simulations.
"""

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class SupportPolicy:
    version: str = "sup-1"
    min_evaluations: int = 5
    min_fits: int = 3
    support_threshold: float = 0.6
    confidence_z: float = 1.28
    max_evaluations_per_cycle: int = 15
    near_decision_margin: int = 2


@dataclass(frozen=True, slots=True)
class CyclePolicy:
    version: str = "cyc-1"
    min_cycle_interval_days: int = 14
    max_cycles: int = 3
    max_cycle_age_days: int = 180
    photo_jaccard_min: float = 0.5
    bio_jaccard_min: float = 0.5
    tags_jaccard_min: float = 0.5
    prompts_jaccard_min: float = 0.5


@dataclass(frozen=True, slots=True)
class AbusePolicy:
    version: str = "abu-1"
    votes_per_minute: int = 30
    daily_cap: int = 300
    fast_vote_seconds: float = 1.5
    burst_window_seconds: int = 60
    burst_votes: int = 20
    new_account_days: int = 2
    extreme_ratio_min_votes: int = 30
    extreme_ratio: float = 0.95


@dataclass(frozen=True, slots=True)
class EvaluationsPolicy:
    preset: str = "default"
    support: SupportPolicy = field(default_factory=SupportPolicy)
    cycle: CyclePolicy = field(default_factory=CyclePolicy)
    abuse: AbusePolicy = field(default_factory=AbusePolicy)


PRESETS: dict[str, EvaluationsPolicy] = {
    "default": EvaluationsPolicy(),
    # Small communities (few Cupids): lower minimums and a lenient z so pairs can be decided with
    # fewer evaluations; costs more false positives (see docs/evaluations/simulations.md).
    "small-community": EvaluationsPolicy(
        preset="small-community",
        support=SupportPolicy(
            version="sup-1-small",
            min_evaluations=3,
            min_fits=2,
            support_threshold=0.6,
            confidence_z=1.0,
            max_evaluations_per_cycle=10,
            near_decision_margin=2,
        ),
    ),
}


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def _check_types(obj: object, name: str) -> None:
    for f in fields(obj):  # type: ignore[arg-type]
        v = getattr(obj, f.name)
        ok = (
            isinstance(v, str) and bool(v.strip())
            if f.name == "version"
            else _is_int(v)
            if f.type in (int, "int")
            else _is_num(v)
        )
        if not ok:
            raise ValueError(f"{name}.{f.name}: invalid value {v!r}")


def _in(name: str, v: float, lo: float, hi: float) -> None:
    if not lo <= v <= hi:
        raise ValueError(f"{name}={v} out of range [{lo}, {hi}]")


def _open01(name: str, v: float) -> None:
    if not 0.0 < v < 1.0:
        raise ValueError(f"{name}={v} must be in (0, 1)")


def validate_policy(policy: EvaluationsPolicy) -> EvaluationsPolicy:
    """Raise ValueError when a value is out of range or inconsistent; returns the policy."""
    s, c, a = policy.support, policy.cycle, policy.abuse
    for obj, name in ((s, "support"), (c, "cycle"), (a, "abuse")):
        _check_types(obj, name)
    _in("support.min_evaluations", s.min_evaluations, 1, 100)
    _in("support.min_fits", s.min_fits, 1, 100)
    _open01("support.support_threshold", s.support_threshold)
    _in("support.confidence_z", s.confidence_z, 0.01, 5.0)
    _in("support.max_evaluations_per_cycle", s.max_evaluations_per_cycle, 1, 200)
    _in("support.near_decision_margin", s.near_decision_margin, 0, 20)
    if not s.min_fits <= s.min_evaluations <= s.max_evaluations_per_cycle:
        raise ValueError("support: min_fits <= min_evaluations <= max_evaluations_per_cycle")
    _in("cycle.min_cycle_interval_days", c.min_cycle_interval_days, 0, 3650)
    _in("cycle.max_cycles", c.max_cycles, 1, 20)
    _in("cycle.max_cycle_age_days", c.max_cycle_age_days, 1, 3650)
    if c.min_cycle_interval_days > c.max_cycle_age_days:
        raise ValueError("cycle: min_cycle_interval_days must not exceed max_cycle_age_days")
    for n in ("photo", "bio", "tags", "prompts"):
        _open01(f"cycle.{n}_jaccard_min", getattr(c, f"{n}_jaccard_min"))
    _in("abuse.votes_per_minute", a.votes_per_minute, 1, 10_000)
    _in("abuse.daily_cap", a.daily_cap, 1, 100_000)
    _in("abuse.fast_vote_seconds", a.fast_vote_seconds, 0.0, 60.0)
    _in("abuse.burst_window_seconds", a.burst_window_seconds, 1, 3600)
    _in("abuse.burst_votes", a.burst_votes, 1, 10_000)
    _in("abuse.new_account_days", a.new_account_days, 0, 365)
    _in("abuse.extreme_ratio_min_votes", a.extreme_ratio_min_votes, 1, 100_000)
    _open01("abuse.extreme_ratio", a.extreme_ratio)
    if a.votes_per_minute > a.daily_cap:
        raise ValueError("abuse: votes_per_minute must not exceed daily_cap")
    return policy


def _merge(base: Any, raw: object, name: str) -> Any:
    if not isinstance(raw, dict):
        raise ValueError(f"{name}: must be an object")
    known = {f.name: f for f in fields(base)}
    unknown = sorted(set(raw) - set(known))
    if unknown:
        raise ValueError(f"{name}: unknown keys {unknown}")
    values: dict[str, Any] = {}
    for key, value in raw.items():
        current = getattr(base, key)
        if isinstance(current, str):
            if not isinstance(value, str):
                raise ValueError(f"{name}.{key}: must be a string")
        elif isinstance(current, bool) or isinstance(value, bool):
            raise ValueError(f"{name}.{key}: invalid value")
        elif isinstance(current, int):
            if not _is_int(value):
                raise ValueError(f"{name}.{key}: must be an integer")
        elif not _is_num(value):
            raise ValueError(f"{name}.{key}: must be a number")
        values[key] = float(value) if isinstance(current, float) else value
    return replace(base, **values)


def load_policy(path: Path | None, preset: str = "default") -> EvaluationsPolicy:
    """Preset, overridden by an optional JSON object `{preset?, support?, cycle?, abuse?}`.

    Unknown keys or invalid values => ValueError."""
    raw: dict[str, Any] = {}
    if path is not None:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read policy file: {exc}") from exc
        if not isinstance(loaded, dict):
            raise ValueError("policy file: must be a JSON object")
        raw = loaded
        unknown = sorted(set(raw) - {"preset", "support", "cycle", "abuse"})
        if unknown:
            raise ValueError(f"policy file: unknown keys {unknown}")
    name = raw.get("preset", preset)
    if not isinstance(name, str) or name not in PRESETS:
        raise ValueError(f"unknown preset {name!r}; available: {sorted(PRESETS)}")
    base = PRESETS[name]
    policy = replace(
        base,
        preset=name,
        support=_merge(base.support, raw["support"], "support")
        if "support" in raw
        else base.support,
        cycle=_merge(base.cycle, raw["cycle"], "cycle") if "cycle" in raw else base.cycle,
        abuse=_merge(base.abuse, raw["abuse"], "abuse") if "abuse" in raw else base.abuse,
    )
    return validate_policy(policy)


def policy_fingerprint(policy: EvaluationsPolicy) -> tuple[str, dict[str, Any]]:
    """(sha256 hex of the canonical JSON, canonical JSON object) for the audit table.

    The preset NAME is not hashed: identical parameters give an identical fingerprint."""
    obj: dict[str, Any] = {
        "support": asdict(policy.support),
        "cycle": asdict(policy.cycle),
        "abuse": asdict(policy.abuse),
    }
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode()).hexdigest(), obj
