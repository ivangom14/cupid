"""Engine configuration (contract §2, §2.4): versioned in code + optional validated JSON."""

import json
import math
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

BUCKET_KEYS = ("affinity", "moderate", "explore", "exposure")


def _default_mix() -> dict[str, float]:
    return {"affinity": 0.35, "moderate": 0.15, "explore": 0.25, "exposure": 0.25}


@dataclass(frozen=True, slots=True)
class EngineConfig:
    version: str = "mm-1"
    affinity_formula_version: str = "aff-1"
    # Affinity weights (aff-1): only components known for BOTH people take part.
    weight_interests: float = 0.40
    weight_lifestyle: float = 0.20
    weight_traits: float = 0.15
    weight_proximity: float = 0.25
    overlap_smoothing: float = 1.0  # overlap = shared / (min(len a, len b) + smoothing)
    # Generation
    pairs_per_seed: int = 6
    max_active_pairs_per_person: int = 30
    scan_budget_rows: int = 400
    seeds_per_run: int = 200
    bucket_mix: dict[str, float] = field(default_factory=_default_mix)
    new_profile_days: int = 7
    nearby_km: int = 10
    # Exposure
    exposure_period_days: int = 7
    max_assignments_per_person_per_period: int = 150
    min_views_target_per_period: int = 5  # soft goal: prioritises, never guarantees or relaxes
    # Equals the evaluations policy `support.max_evaluations_per_cycle` (start-up check, ADR 0017).
    max_assignments_per_pair: int = 15
    # Assignment
    assignment_ttl_minutes: int = 30
    max_open_per_cupid: int = 3
    selection_window: int = 200
    on_demand_seeds: int = 10
    reconcile_batch: int = 500
    reconcile_stale_hours: int = 24
    media_url_ttl_seconds: int = 900


DEFAULT_CONFIG = EngineConfig()

# name -> (type, min, max) for scalar fields; floats for weights.
_RANGES: dict[str, tuple[type, float, float]] = {
    "weight_interests": (float, 0.0, 100.0),
    "weight_lifestyle": (float, 0.0, 100.0),
    "weight_traits": (float, 0.0, 100.0),
    "weight_proximity": (float, 0.0, 100.0),
    "overlap_smoothing": (float, 0.0, 10.0),
    "pairs_per_seed": (int, 1, 100),
    "max_active_pairs_per_person": (int, 1, 1000),
    "scan_budget_rows": (int, 1, 100_000),
    "seeds_per_run": (int, 1, 100_000),
    "new_profile_days": (int, 0, 365),
    "nearby_km": (int, 0, 1000),
    "exposure_period_days": (int, 1, 365),
    "max_assignments_per_person_per_period": (int, 1, 100_000),
    "min_views_target_per_period": (int, 0, 100_000),
    "max_assignments_per_pair": (int, 1, 1000),
    "assignment_ttl_minutes": (int, 1, 1440),
    "max_open_per_cupid": (int, 1, 20),
    "selection_window": (int, 1, 10_000),
    "on_demand_seeds": (int, 0, 1000),
    "reconcile_batch": (int, 1, 100_000),
    "reconcile_stale_hours": (int, 1, 24 * 365),
    "media_url_ttl_seconds": (int, 30, 86_400),
}
_STRINGS = ("version", "affinity_formula_version")


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def validate_config(config: EngineConfig) -> EngineConfig:
    """Raise ValueError when out of range; returns the config for chaining."""
    for name, (kind, low, high) in _RANGES.items():
        value = getattr(config, name)
        if kind is int and (isinstance(value, bool) or not isinstance(value, int)):
            raise ValueError(f"{name}: se esperaba un entero")
        if not _is_number(value) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{name}: fuera de rango [{low}, {high}]")
    for name in _STRINGS:
        value = getattr(config, name)
        if not isinstance(value, str) or not value.strip() or len(value) > 32:
            raise ValueError(f"{name}: texto no válido")
    weights = (
        config.weight_interests,
        config.weight_lifestyle,
        config.weight_traits,
        config.weight_proximity,
    )
    if sum(weights) <= 0 or config.weight_proximity <= 0:
        raise ValueError("pesos: la proximidad debe pesar > 0")
    mix = config.bucket_mix
    if set(mix) != set(BUCKET_KEYS):
        raise ValueError(f"bucket_mix: claves obligatorias {BUCKET_KEYS}")
    if any(not _is_number(v) or not 0 <= v <= 1 for v in mix.values()):
        raise ValueError("bucket_mix: valores en [0, 1]")
    if abs(sum(mix.values()) - 1.0) > 1e-6:
        raise ValueError("bucket_mix: debe sumar 1")
    return config


def load_engine_config(path: Path | None) -> EngineConfig:
    """Defaults, overridden by an optional JSON object. Unknown keys / bad values => ValueError."""
    if path is None:
        return validate_config(DEFAULT_CONFIG)
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"configuración ilegible: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("la configuración debe ser un objeto JSON")
    known = {f.name for f in fields(EngineConfig)}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ValueError(f"claves desconocidas: {unknown}")
    values = dict(raw)
    if "bucket_mix" in values:
        mix = values["bucket_mix"]
        if not isinstance(mix, dict):
            raise ValueError("bucket_mix debe ser un objeto")
        values["bucket_mix"] = dict(mix)
    return validate_config(replace(DEFAULT_CONFIG, **values))
