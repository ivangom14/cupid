import json
from pathlib import Path

import pytest

from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG, load_engine_config
from cupid_api.modules.matchmaking.domain.model import SparkKind
from cupid_api.modules.matchmaking.domain.sparks import sparks_for
from cupid_api.modules.profiles.domain.catalog import (
    INTEREST_LABELS,
    InterestId,
    LifestyleId,
    TraitId,
)
from tests.matchmaking.domain.factories import make

Int = InterestId


def test_sparks_priority_limits_and_labels() -> None:
    a = make(
        interests=frozenset({Int.RUNNING, Int.YOGA, Int.CYCLING}),
        lifestyle=frozenset({LifestyleId.EARLY_BIRD, LifestyleId.NIGHT_OWL}),
        traits=frozenset({TraitId.CALM, TraitId.HUMOR}),
    )
    b = make(interests=a.interests, lifestyle=a.lifestyle, traits=a.traits)
    sp = sparks_for(a, b, 3.0)
    assert [s.kind for s in sp] == [
        SparkKind.INTEREST,
        SparkKind.INTEREST,
        SparkKind.LIFESTYLE,
        SparkKind.TRAIT,
    ]  # nearby cut by the max of 4
    assert sp[0].label == INTEREST_LABELS[InterestId(sp[0].id or "")]
    assert sp == sparks_for(b, a, 3.0)


def test_sparks_nearby_and_empty() -> None:
    a = make(interests=frozenset({Int.RUNNING}))
    b = make(interests=frozenset({Int.YOGA}))
    assert sparks_for(a, b, 50.0) == []
    near = sparks_for(a, b, 10.0)
    assert [s.kind for s in near] == [SparkKind.NEARBY] and near[0].label == "Viven cerca"
    assert sparks_for(a, b, None) == []


def test_default_config_valid_and_mix_sums_to_one() -> None:
    assert abs(sum(DEFAULT_CONFIG.bucket_mix.values()) - 1) < 1e-9
    assert load_engine_config(None) == DEFAULT_CONFIG


def _write(tmp_path: Path, data: object) -> Path:
    p = tmp_path / "c.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def test_load_overrides(tmp_path: Path) -> None:
    cfg = load_engine_config(_write(tmp_path, {"pairs_per_seed": 8, "version": "mm-2"}))
    assert cfg.pairs_per_seed == 8 and cfg.version == "mm-2" and cfg.nearby_km == 10


@pytest.mark.parametrize(
    "data",
    [
        {"nope": 1},
        {"pairs_per_seed": 0},
        {"pairs_per_seed": "6"},
        {"pairs_per_seed": True},
        {"nearby_km": -1},
        {"bucket_mix": {"affinity": 0.5, "moderate": 0.5, "explore": 0.5, "exposure": 0}},
        {"bucket_mix": {"affinity": 1.0}},
        {"weight_proximity": 0},
        [1, 2],
    ],
)
def test_load_rejects_invalid(tmp_path: Path, data: object) -> None:
    with pytest.raises(ValueError):
        load_engine_config(_write(tmp_path, data))


def test_load_rejects_bad_json(tmp_path: Path) -> None:
    p = tmp_path / "c.json"
    p.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        load_engine_config(p)
    with pytest.raises(ValueError):
        load_engine_config(tmp_path / "missing.json")
