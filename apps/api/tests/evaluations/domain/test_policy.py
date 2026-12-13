"""Pure tests of policy validation, loading and fingerprints."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from cupid_api.modules.evaluations.domain.policy import (
    PRESETS,
    EvaluationsPolicy,
    SupportPolicy,
    load_policy,
    policy_fingerprint,
    validate_policy,
)


def with_support(**kw: object) -> EvaluationsPolicy:
    return replace(EvaluationsPolicy(), support=replace(SupportPolicy(), **kw))  # type: ignore[arg-type]


def test_presets_are_valid_and_versioned_distinctly() -> None:
    assert {"default", "small-community"} <= set(PRESETS)
    for name, p in PRESETS.items():
        assert p.preset == name
        validate_policy(p)
    assert PRESETS["default"].support != PRESETS["small-community"].support
    assert PRESETS["default"].support.version != PRESETS["small-community"].support.version
    assert 10 <= PRESETS["default"].support.max_evaluations_per_cycle <= 20


@pytest.mark.parametrize(
    "kw",
    [
        {"min_evaluations": 0},
        {"min_fits": 6},  # > min_evaluations
        {"min_evaluations": 16},  # > max
        {"support_threshold": 0.0},
        {"support_threshold": 1.0},
        {"confidence_z": 0.0},
        {"confidence_z": -1.0},
        {"confidence_z": float("nan")},
        {"max_evaluations_per_cycle": 0},
        {"near_decision_margin": -1},
        {"version": ""},
        {"min_evaluations": True},
        {"min_evaluations": 5.5},
    ],
)
def test_invalid_support_values(kw: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        validate_policy(with_support(**kw))


def test_invalid_cycle_and_abuse_values() -> None:
    base = EvaluationsPolicy()
    for cyc in (
        {"max_cycles": 0},
        {"photo_jaccard_min": 1.0},
        {"bio_jaccard_min": 0.0},
        {"min_cycle_interval_days": 400},
        {"max_cycle_age_days": 0},
    ):
        with pytest.raises(ValueError):
            validate_policy(replace(base, cycle=replace(base.cycle, **cyc)))
    for abu in ({"votes_per_minute": 0}, {"daily_cap": 10}, {"extreme_ratio": 1.0}):
        with pytest.raises(ValueError):
            validate_policy(replace(base, abuse=replace(base.abuse, **abu)))


def write(tmp_path: Path, obj: object) -> Path:
    f = tmp_path / "policy.json"
    f.write_text(json.dumps(obj), encoding="utf-8")
    return f


def test_load_defaults_and_preset() -> None:
    assert load_policy(None) == PRESETS["default"]
    assert load_policy(None, "small-community") == PRESETS["small-community"]
    with pytest.raises(ValueError):
        load_policy(None, "nope")


def test_load_overrides(tmp_path: Path) -> None:
    f = write(
        tmp_path,
        {
            "preset": "small-community",
            "support": {"version": "sup-x", "support_threshold": 0.7},
            "cycle": {"max_cycles": 2},
            "abuse": {"daily_cap": 400},
        },
    )
    p = load_policy(f)
    assert p.preset == "small-community"
    assert (p.support.version, p.support.support_threshold) == ("sup-x", 0.7)
    assert p.support.min_evaluations == PRESETS["small-community"].support.min_evaluations
    assert p.cycle.max_cycles == 2 and p.abuse.daily_cap == 400


def test_load_integer_valued_float_is_accepted(tmp_path: Path) -> None:
    p = load_policy(write(tmp_path, {"support": {"confidence_z": 2}}))
    assert p.support.confidence_z == 2.0 and isinstance(p.support.confidence_z, float)


@pytest.mark.parametrize(
    "obj",
    [
        {"unknown": 1},
        {"support": {"nope": 1}},
        {"cycle": {"max_cycles": "3"}},
        {"support": {"min_evaluations": 2.5}},
        {"support": {"min_fits": True}},
        {"support": {"min_fits": 9}},
        {"support": []},
        {"preset": "missing"},
        [],
    ],
)
def test_load_rejects_bad_files(tmp_path: Path, obj: object) -> None:
    with pytest.raises(ValueError):
        load_policy(write(tmp_path, obj))


def test_load_rejects_missing_and_malformed(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        load_policy(tmp_path / "absent.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        load_policy(bad)


def test_fingerprint_is_canonical_and_sensitive() -> None:
    digest, obj = policy_fingerprint(PRESETS["default"])
    assert len(digest) == 64
    assert digest == policy_fingerprint(PRESETS["default"])[0]
    assert set(obj) == {"support", "cycle", "abuse"}
    assert obj["support"]["version"] == PRESETS["default"].support.version
    assert digest != policy_fingerprint(PRESETS["small-community"])[0]
    assert digest != policy_fingerprint(with_support(min_evaluations=6, min_fits=3))[0]
    renamed = replace(PRESETS["default"], preset="other")
    assert policy_fingerprint(renamed)[0] == digest
