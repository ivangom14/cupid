"""Recommendation policy `rec-1` (pure): presets, validation, versioning."""

import pytest

from cupid_api.modules.connections.domain.policy import (
    PRESETS,
    RecommendationPolicy,
    load_recommendation_policy,
    validate_policy,
    with_overrides,
)


def test_default_values_are_the_documented_ones() -> None:
    p = load_recommendation_policy()
    assert (p.version, p.attribution_version) == ("rec-1", "attr-1")
    assert (p.ttl_days, p.max_pending_per_person, p.max_open_per_person) == (14, 10, 20)
    assert (p.page_size, p.max_page_size, p.undo_window_seconds) == (5, 10, 600)
    assert (p.max_reversals_per_recommendation, p.max_recoveries_per_recommendation) == (3, 1)


def test_small_community_only_lengthens_the_life_and_has_its_own_version() -> None:
    small, default = load_recommendation_policy("small-community"), PRESETS["default"]
    assert small.version != default.version and small.ttl_days == 21
    for field in (
        "max_pending_per_person",
        "max_open_per_person",
        "page_size",
        "undo_window_seconds",
    ):
        assert getattr(small, field) == getattr(default, field)


def test_unknown_preset_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown"):
        load_recommendation_policy("generous")


@pytest.mark.parametrize(
    "changes",
    [
        {"ttl_days": 0},
        {"max_pending_per_person": 0},
        {"max_pending_per_person": 30, "max_open_per_person": 20},  # pending cap above the open cap
        {"page_size": 11},  # above max_page_size
        {"page_size": 0},
        {"undo_window_seconds": -1},
        {"max_recoveries_per_recommendation": 4},  # more recoveries than reversals
        {"media_url_ttl_seconds": 30},
        {"generation_batch": 0},
        {"operations_retention_days": 0},
        {"version": "  "},
    ],
)
def test_invalid_policies_are_rejected(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="invalid"):
        with_overrides(RecommendationPolicy(), **changes)


def test_validate_policy_returns_the_same_policy_and_overrides_do_not_mutate() -> None:
    base = RecommendationPolicy()
    assert validate_policy(base) is base
    changed = with_overrides(base, version="rec-x", ttl_days=7)
    assert changed.ttl_days == 7 and base.ttl_days == 14


def test_the_policy_is_immutable() -> None:
    with pytest.raises(AttributeError):
        RecommendationPolicy().ttl_days = 3  # type: ignore[misc]
