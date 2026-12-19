"""Pure rules of the connection state machines: decisions, reversals, closing, expiry, ranking."""

from datetime import UTC, datetime, timedelta

import pytest

from cupid_api.modules.connections.domain.policy import RecommendationPolicy
from cupid_api.modules.connections.domain.rules import (
    CloseReason,
    DecideOutcome,
    Decision,
    PairLock,
    ParticipantState,
    ParticipationView,
    RankInput,
    RevertDenial,
    RevertKind,
    both_interested,
    can_revert,
    close_reason,
    decide,
    expires_at,
    lock_after_close,
    rank_key,
    wilson_lower,
)

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
POLICY = RecommendationPolicy()
P, INT, D = ParticipantState.PENDING, ParticipantState.INTERESTED, ParticipantState.DECLINED


def view(
    state: ParticipantState,
    *,
    ago: int = 60,
    reversals: int = 0,
    recoveries: int = 0,
    latest: bool = True,
) -> ParticipationView:
    decided = None if state is P else NOW - timedelta(seconds=ago)
    return ParticipationView(state, decided, reversals, recoveries, latest)


# ----------------------------------------------------------------------------- decide
@pytest.mark.parametrize(
    ("current", "decision", "outcome"),
    [
        (P, Decision.INTERESTED, DecideOutcome.RECORDED),
        (P, Decision.DECLINED, DecideOutcome.RECORDED),
        (INT, Decision.INTERESTED, DecideOutcome.REPLAYED),
        (D, Decision.DECLINED, DecideOutcome.REPLAYED),
        (INT, Decision.DECLINED, DecideOutcome.CONFLICT),
        (D, Decision.INTERESTED, DecideOutcome.CONFLICT),
    ],
)
def test_decide_table(
    current: ParticipantState, decision: Decision, outcome: DecideOutcome
) -> None:
    assert decide(current, decision) is outcome


# ----------------------------------------------------------------------------- reversals
def test_undo_needs_the_latest_decision_inside_the_window() -> None:
    assert can_revert(RevertKind.UNDO, view(INT, ago=599), NOW, POLICY).allowed
    assert can_revert(RevertKind.UNDO, view(D, ago=600), NOW, POLICY).allowed
    late = can_revert(RevertKind.UNDO, view(INT, ago=601), NOW, POLICY)
    assert (late.allowed, late.denial) == (False, RevertDenial.WINDOW_PASSED)
    stale = can_revert(RevertKind.UNDO, view(INT, latest=False), NOW, POLICY)
    assert stale.denial is RevertDenial.NOT_LATEST


def test_nothing_to_revert_while_pending() -> None:
    for kind in RevertKind:
        verdict = can_revert(kind, view(P), NOW, POLICY)
        assert (verdict.allowed, verdict.denial) == (False, RevertDenial.WRONG_STATE)


def test_withdraw_only_an_interest_at_any_time() -> None:
    assert can_revert(RevertKind.WITHDRAW, view(INT, ago=10**6, latest=False), NOW, POLICY).allowed
    denied = can_revert(RevertKind.WITHDRAW, view(D), NOW, POLICY)
    assert denied.denial is RevertDenial.WRONG_STATE


def test_recover_only_a_decline_and_only_once_outside_the_window() -> None:
    assert can_revert(RevertKind.RECOVER, view(INT), NOW, POLICY).denial is RevertDenial.WRONG_STATE
    first = can_revert(RevertKind.RECOVER, view(D, ago=10**5), NOW, POLICY)
    assert first.allowed and first.counts_as_recovery
    second = can_revert(RevertKind.RECOVER, view(D, ago=10**5, recoveries=1), NOW, POLICY)
    assert (second.allowed, second.denial) == (False, RevertDenial.LIMIT_REACHED)


def test_recovering_inside_the_undo_window_does_not_spend_the_allowance() -> None:
    verdict = can_revert(RevertKind.RECOVER, view(D, ago=30, recoveries=1), NOW, POLICY)
    assert verdict.allowed and not verdict.counts_as_recovery
    not_latest = can_revert(RevertKind.RECOVER, view(D, ago=30, latest=False), NOW, POLICY)
    assert not_latest.allowed and not_latest.counts_as_recovery


def test_the_reversal_budget_is_per_recommendation() -> None:
    capped = view(INT, reversals=POLICY.max_reversals_per_recommendation)
    for kind in RevertKind:
        assert can_revert(kind, capped, NOW, POLICY).denial is RevertDenial.LIMIT_REACHED
    assert can_revert(RevertKind.WITHDRAW, view(INT, reversals=2), NOW, POLICY).allowed


def test_reversal_rules_see_only_the_callers_own_participation() -> None:
    fields = {f for f in ParticipationView.__slots__}
    assert fields == {"state", "decided_at", "reversals", "recoveries", "is_latest_decision"}


# ----------------------------------------------------------------------------- the match condition
def test_both_interested_is_the_only_match_condition() -> None:
    assert both_interested([INT, INT]) is True
    for pair in ([INT, P], [INT, D], [D, D], [P, P], [INT], [INT, INT, INT], []):
        assert both_interested(pair) is False


# ----------------------------------------------------------------------------- closing
def test_closing_remembers_a_decline_and_only_a_decline() -> None:
    assert close_reason(CloseReason.EXPIRED, [P, P]) is CloseReason.EXPIRED
    assert close_reason(CloseReason.EXPIRED, [INT, P]) is CloseReason.EXPIRED
    assert close_reason(CloseReason.EXPIRED, [INT, D]) is CloseReason.DECLINED
    assert close_reason(CloseReason.INVALIDATED, [D, P]) is CloseReason.DECLINED
    assert close_reason(CloseReason.INVALIDATED, [INT, INT]) is CloseReason.INVALIDATED


def test_the_pair_lock_left_after_closing() -> None:
    assert lock_after_close(CloseReason.DECLINED) is PairLock.DECLINED
    assert lock_after_close(CloseReason.EXPIRED) is None
    assert lock_after_close(CloseReason.INVALIDATED) is None


def test_expiry_is_available_at_plus_the_ttl() -> None:
    assert expires_at(NOW, POLICY) == NOW + timedelta(days=14)
    assert expires_at(NOW, RecommendationPolicy(ttl_days=21)) == NOW + timedelta(days=21)


# ----------------------------------------------------------------------------- ranking
def rank(
    fits: int = 5, n: int = 5, sparks: int = 0, available: int = 0, left_days: int = 10
) -> tuple[int, int, int, float]:
    r = RankInput(
        fits, n, sparks, NOW - timedelta(hours=available), NOW + timedelta(days=left_days)
    )
    return rank_key(r, NOW, POLICY)


def test_wilson_lower_is_monotone_and_bounded() -> None:
    assert wilson_lower(0, 0) == 0.0
    assert 0 < wilson_lower(4, 5) < wilson_lower(5, 5) < 1
    assert wilson_lower(5, 5) < wilson_lower(10, 10)  # same ratio, more evidence


def test_more_support_comes_first_then_expiring_then_sparks_then_freshness() -> None:
    assert rank(fits=10, n=10) < rank(fits=4, n=5)  # smaller key sorts first
    assert rank(left_days=1) < rank(left_days=10)  # expiring soon within the same band
    assert rank(sparks=3) < rank(sparks=1)
    assert rank(available=1) < rank(available=5)  # newer first (keys are ascending)


def test_sparks_cannot_overtake_support() -> None:
    assert rank(fits=10, n=10, sparks=0) < rank(fits=4, n=5, sparks=10)


def test_the_rank_key_has_no_input_about_the_other_person() -> None:
    assert set(RankInput.__slots__) == {
        "support_fits",
        "support_valid_count",
        "sparks",
        "available_at",
        "expires_at",
    }
