"""Pure tests of the community support rule (contract §2, ADR 0017)."""

import random
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from cupid_api.modules.evaluations.domain.model import (
    EMPTY_AGGREGATE,
    Decision,
    SupportCounts,
    SupportState,
    VoteEvent,
)
from cupid_api.modules.evaluations.domain.policy import PRESETS, SupportPolicy
from cupid_api.modules.evaluations.domain.support import (
    apply_vote,
    assignment_priority,
    collecting_open,
    decide,
    replay,
    wilson_bounds,
)

T0 = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
P = SupportPolicy(
    min_evaluations=5,
    min_fits=3,
    support_threshold=0.6,
    confidence_z=1.0,
    max_evaluations_per_cycle=12,
    near_decision_margin=2,
)


def counts(fits: int, no_fits: int) -> SupportCounts:
    return SupportCounts(fits, no_fits)


def vote(i: int, decision: Decision, valid: bool = True) -> VoteEvent:
    return VoteEvent(uuid.UUID(int=i + 1), T0 + timedelta(seconds=i), decision, valid)


# --- Wilson: reference values computed by hand (z = 1) ------------------------------------


@pytest.mark.parametrize(
    ("fits", "n", "lower", "upper"),
    [
        (5, 5, 0.8333, 1.0),  # (1.1 - 0.1) / 1.2
        (4, 5, 0.5793, 0.9208),  # (0.9 - sqrt(0.042)) / 1.2
        (3, 6, 0.3110, 0.6890),
        (1, 10, 0.0389, 0.2339),
        (15, 30, 0.4102, 0.5898),
        (0, 5, 0.0, 0.1667),  # (0.1 + 0.1) / 1.2
        (1, 1, 0.5, 1.0),  # centre 1.5, spread 0.5, denominator 2
    ],
)
def test_wilson_reference_values(fits: int, n: int, lower: float, upper: float) -> None:
    lo, hi = wilson_bounds(fits, n, 1.0)
    assert lo == pytest.approx(lower, abs=1e-4)
    assert hi == pytest.approx(upper, abs=1e-4)


def test_wilson_n_zero_and_bounds_inside_unit_interval() -> None:
    assert wilson_bounds(0, 0, 1.64) == (0.0, 1.0)
    for n in range(1, 40):
        for f in range(n + 1):
            lo, hi = wilson_bounds(f, n, 1.64)
            assert 0.0 <= lo <= f / n <= hi <= 1.0


def test_wilson_wider_with_larger_z_and_smaller_n() -> None:
    lo1, hi1 = wilson_bounds(4, 5, 1.0)
    lo2, hi2 = wilson_bounds(4, 5, 1.64)
    assert lo2 < lo1 and hi2 > hi1
    assert wilson_bounds(8, 10, 1.0)[0] > lo1


def test_wilson_all_positive_symmetry() -> None:
    lo, hi = wilson_bounds(0, 7, 1.28)
    lo2, hi2 = wilson_bounds(7, 7, 1.28)
    assert lo == 0.0 and hi2 == pytest.approx(1.0)
    assert hi == pytest.approx(1 - lo2)


# --- decide --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fits", "no_fits", "state"),
    [
        (0, 0, SupportState.PENDING),
        (1, 0, SupportState.COLLECTING),  # below min_evaluations
        (2, 2, SupportState.COLLECTING),
        (5, 0, SupportState.SUPPORTED),  # lower 0.8333
        (4, 1, SupportState.COLLECTING),  # lower 0.5793 < 0.6, upper 0.92 >= 0.6
        (3, 3, SupportState.COLLECTING),  # upper 0.689 >= 0.6
        (1, 9, SupportState.NOT_SUPPORTED),  # upper 0.234 < 0.6
        (0, 5, SupportState.NOT_SUPPORTED),
        (15, 15, SupportState.NOT_SUPPORTED),  # upper 0.5898 < 0.6 (z=1)
        (6, 1, SupportState.SUPPORTED),  # lower ~0.6446
    ],
)
def test_decide_states(fits: int, no_fits: int, state: SupportState) -> None:
    assert decide(counts(fits, no_fits), P).state is state


def test_decide_confidence_is_rounded_thousandths_of_lower_bound() -> None:
    d = decide(counts(5, 0), P)
    assert d.confidence == round(1000 * d.lower) == 833
    assert decide(counts(0, 0), P).confidence == 0


def test_min_fits_blocks_support_even_with_high_lower_bound() -> None:
    policy = SupportPolicy(min_evaluations=5, min_fits=6, max_evaluations_per_cycle=12)
    assert decide(counts(5, 0), policy).state is SupportState.COLLECTING


def test_min_evaluations_gate_applies_to_both_decisions() -> None:
    assert decide(counts(4, 0), P).state is SupportState.COLLECTING
    assert decide(counts(0, 4), P).state is SupportState.COLLECTING


def test_exact_threshold_is_supported() -> None:
    # lower bound of 5/5 at z=1 is 0.8333...: a threshold equal to it supports the pair.
    lo, _ = wilson_bounds(5, 5, 1.0)
    policy = SupportPolicy(min_evaluations=5, min_fits=3, support_threshold=lo, confidence_z=1.0)
    assert decide(counts(5, 0), policy).state is SupportState.SUPPORTED
    above = SupportPolicy(
        min_evaluations=5, min_fits=3, support_threshold=lo + 1e-6, confidence_z=1.0
    )
    assert decide(counts(5, 0), above).state is SupportState.COLLECTING


def test_inconclusive_at_max_without_decision() -> None:
    policy = SupportPolicy(
        min_evaluations=5,
        min_fits=3,
        support_threshold=0.6,
        confidence_z=1.64,
        max_evaluations_per_cycle=12,
    )
    assert decide(counts(6, 5), policy).state is SupportState.COLLECTING
    assert decide(counts(6, 6), policy).state is SupportState.INCONCLUSIVE
    assert decide(counts(7, 6), policy).state is SupportState.INCONCLUSIVE


def test_supported_wins_over_inconclusive() -> None:
    assert decide(counts(12, 0), P).state is SupportState.SUPPORTED


def test_collecting_open_only_pending_or_collecting() -> None:
    for c, expected in [((0, 0), True), ((2, 2), True), ((5, 0), False), ((0, 6), False)]:
        assert collecting_open(decide(counts(*c), P), P) is expected


@pytest.mark.parametrize(
    ("fits", "no_fits", "state"),
    [
        (5, 5, SupportState.COLLECTING),  # n=10: lower 0.349, upper 0.651
        (5, 0, SupportState.SUPPORTED),
        (4, 1, SupportState.COLLECTING),
        (6, 1, SupportState.SUPPORTED),
    ],
)
def test_default_preset_states(fits: int, no_fits: int, state: SupportState) -> None:
    assert decide(counts(fits, no_fits), PRESETS["default"].support).state is state


def test_decision_is_deterministic() -> None:
    assert decide(counts(4, 3), P) == decide(counts(4, 3), P)


# --- priority ------------------------------------------------------------------------------


def prio(f: int, nf: int, policy: SupportPolicy = P) -> int:
    c = counts(f, nf)
    return assignment_priority(c, decide(c, policy), policy)


def test_priority_zero_without_votes_or_when_closed() -> None:
    assert prio(0, 0) == 0
    assert prio(5, 0) == 0  # supported
    assert prio(0, 6) == 0  # not supported


def test_priority_in_progress_and_near_decision() -> None:
    assert prio(1, 0) == 1  # 4 missing for min_evaluations, margin 2
    assert prio(2, 1) == 2  # 2 missing for min_evaluations
    assert prio(3, 3) == 2
    assert prio(1, 0, SupportPolicy(near_decision_margin=0)) == 1


def test_priority_wilson_can_decide_within_margin() -> None:
    policy = SupportPolicy(
        min_evaluations=3,
        min_fits=2,
        support_threshold=0.6,
        max_evaluations_per_cycle=12,
        near_decision_margin=2,
    )
    # n=7 collecting (3/4 -> 4/3 ...): two more unanimous fits reach the support threshold
    c = counts(4, 3)
    d = decide(c, policy)
    assert d.state is SupportState.COLLECTING
    assert assignment_priority(c, d, policy) == 2


def test_priority_range() -> None:
    for f in range(13):
        for nf in range(13 - f):
            assert 0 <= prio(f, nf) <= 3


# --- apply_vote / replay -------------------------------------------------------------------


def chain(votes: list[VoteEvent], policy: SupportPolicy = P):  # type: ignore[no-untyped-def]
    agg = EMPTY_AGGREGATE
    for v in sorted(votes, key=lambda v: (v.at, v.id)):
        agg = apply_vote(agg, v, policy)
    return agg


def test_state_transitions_and_timestamps() -> None:
    votes = [vote(i, Decision.FIT) for i in range(5)]
    agg = EMPTY_AGGREGATE
    states = []
    for v in votes:
        agg = apply_vote(agg, v, P)
        states.append(agg.state)
    assert states == [SupportState.COLLECTING] * 4 + [SupportState.SUPPORTED]
    assert agg.first_vote_at == votes[0].at
    assert agg.last_vote_at == votes[4].at
    assert agg.supported_at == votes[4].at == agg.decided_at
    # supported_at is retained while supported
    agg = apply_vote(agg, vote(5, Decision.FIT), P)
    assert agg.supported_at == votes[4].at


def test_supported_at_cleared_and_retaken_when_support_is_lost() -> None:
    strict = SupportPolicy(
        min_evaluations=5, min_fits=3, support_threshold=0.6, max_evaluations_per_cycle=40
    )
    votes = [vote(i, Decision.FIT) for i in range(5)] + [
        vote(5 + i, Decision.NO_FIT) for i in range(8)
    ]
    agg = EMPTY_AGGREGATE
    seen = []
    for v in votes:
        agg = apply_vote(agg, v, strict)
        seen.append((agg.state, agg.supported_at, agg.decided_at))
    first_support_at = votes[4].at
    assert seen[4][1] == first_support_at
    # at some point support is lost (5/8: lower < 0.6); then supported_at must be None
    lost = next(i for i, (s, *_) in enumerate(seen) if i > 4 and s is not SupportState.SUPPORTED)
    assert seen[lost][1] is None
    assert seen[lost - 1][1] == first_support_at


def test_not_supported_sets_decided_at_only() -> None:
    agg = chain([vote(i, Decision.NO_FIT) for i in range(5)])
    assert agg.state is SupportState.NOT_SUPPORTED
    assert agg.decided_at == vote(4, Decision.NO_FIT).at
    assert agg.supported_at is None


def test_invalid_votes_do_not_count() -> None:
    votes = [vote(0, Decision.FIT), vote(1, Decision.NO_FIT, valid=False)]
    agg = chain(votes)
    assert agg.counts == counts(1, 0)
    assert agg.first_vote_at == agg.last_vote_at == votes[0].at
    assert apply_vote(EMPTY_AGGREGATE, votes[1], P) is EMPTY_AGGREGATE
    assert replay([votes[1]], P) == EMPTY_AGGREGATE


def test_max_evaluations_reached_is_inconclusive_with_decided_at() -> None:
    policy = SupportPolicy(
        min_evaluations=5,
        min_fits=3,
        support_threshold=0.6,
        confidence_z=1.64,
        max_evaluations_per_cycle=12,
    )
    votes = [vote(i, Decision.FIT if i % 2 == 0 else Decision.NO_FIT) for i in range(12)]
    agg = chain(votes, policy)
    assert agg.state is SupportState.INCONCLUSIVE
    assert agg.decided_at == votes[11].at
    assert agg.supported_at is None


@pytest.mark.parametrize("seed", range(40))
@pytest.mark.parametrize("preset", ["default", "small-community"])
def test_apply_vote_equals_replay_random_sequences(seed: int, preset: str) -> None:
    rng = random.Random(seed)  # noqa: S311
    policy = PRESETS[preset].support
    bias = rng.choice([0.1, 0.5, 0.9])
    n = rng.randint(0, 30)
    votes = [
        VoteEvent(
            uuid.UUID(int=rng.getrandbits(128)),
            T0 + timedelta(seconds=rng.randint(0, 20)),  # many equal timestamps: id breaks ties
            Decision.FIT if rng.random() < bias else Decision.NO_FIT,
            rng.random() > 0.2,
        )
        for _ in range(n)
    ]
    shuffled = votes[:]
    rng.shuffle(shuffled)
    assert chain(votes, policy) == replay(shuffled, policy) == replay(votes, policy)


def test_replay_empty_is_empty_aggregate() -> None:
    assert replay([], P) == EMPTY_AGGREGATE


def test_policy_change_recomputes_state_from_votes() -> None:
    votes = [vote(i, Decision.FIT) for i in range(4)] + [vote(4, Decision.NO_FIT)]
    assert replay(votes, P).state is SupportState.COLLECTING  # 4/1: lower 0.579
    lenient = SupportPolicy(
        min_evaluations=5, min_fits=3, support_threshold=0.5, max_evaluations_per_cycle=12
    )
    agg = replay(votes, lenient)
    assert agg.state is SupportState.SUPPORTED
    assert agg.supported_at == votes[4].at
    strict = SupportPolicy(
        min_evaluations=5, min_fits=3, support_threshold=0.9, max_evaluations_per_cycle=12
    )
    assert replay(votes, strict).state is SupportState.COLLECTING


def test_presets_decide_distinct_versions() -> None:
    assert PRESETS["default"].support.version != PRESETS["small-community"].support.version
    small = PRESETS["small-community"].support
    assert decide(counts(3, 0), small).state is SupportState.SUPPORTED
    assert decide(counts(3, 0), PRESETS["default"].support).state is SupportState.COLLECTING
