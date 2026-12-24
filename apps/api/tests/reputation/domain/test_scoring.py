"""Pure scoring of reputation `rep-1` (ADR 0025 §2-§4)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from cupid_api.modules.reputation.domain.policy import load_reputation_policy, with_overrides
from cupid_api.modules.reputation.domain.scoring import (
    AbuseContext,
    ContributionFact,
    classify,
    compute_stats,
    conservative_score,
    tier_of,
)
from cupid_api.modules.reputation.domain.vocabulary import AnomalyKind, Feedback, Outcome, Tier

P = load_reputation_policy()
T0 = datetime(2026, 1, 15, tzinfo=UTC)


def fact(
    status: str = "matched",
    *,
    close_reason: str | None = None,
    nobody_decided: bool = False,
    at: datetime | None = None,
    reciprocal: bool = False,
    low: Feedback | None = None,
    high: Feedback | None = None,
    members: tuple[uuid.UUID, uuid.UUID] | None = None,
) -> ContributionFact:
    a, b = members or (uuid.uuid4(), uuid.uuid4())
    return ContributionFact(
        opportunity_id=uuid.uuid4(),
        member_low=min(a, b),
        member_high=max(a, b),
        status=status,
        close_reason=close_reason,
        nobody_decided=nobody_decided,
        resolved_at=None if status == "open" else (at or T0),
        match_id=uuid.uuid4() if status == "matched" else None,
        reciprocal=reciprocal,
        feedback_low=low,
        feedback_high=high,
    )


def history(
    successes: int, misses: int, *, start: datetime = T0, months: int = 1
) -> list[ContributionFact]:
    out = []
    for i in range(successes):
        out.append(fact(at=start + timedelta(days=31 * (i % months))))
    out += [fact("closed", close_reason="declined", at=start) for _ in range(misses)]
    return out


class TestClassify:
    def test_open_is_pending(self) -> None:
        assert classify(fact("open"), P).outcome is Outcome.PENDING

    def test_plain_match_is_base_value(self) -> None:
        c = classify(fact(), P)
        assert c.outcome is Outcome.SUCCESS and c.value == pytest.approx(0.60)

    def test_reciprocal_and_feedback_bonuses_cap_at_one(self) -> None:
        c = classify(fact(reciprocal=True, low=Feedback.POSITIVE, high=Feedback.POSITIVE), P)
        assert c.value == pytest.approx(1.0)
        one = classify(fact(reciprocal=True, low=Feedback.POSITIVE), P)
        assert one.value == pytest.approx(0.925)

    def test_negative_feedback_never_penalises(self) -> None:
        neg = classify(fact(low=Feedback.NEGATIVE, high=Feedback.NEGATIVE), P)
        assert neg.value == pytest.approx(0.60)

    @pytest.mark.parametrize("reason", ["declined", "expired"])
    def test_closed_without_match_is_a_zero_miss(self, reason: str) -> None:
        c = classify(fact("closed", close_reason=reason), P)
        assert c.outcome is Outcome.MISS and c.value == 0

    def test_invalidated_or_never_seen_is_neutral(self) -> None:
        assert classify(fact("closed", close_reason="invalidated"), P).outcome is Outcome.NEUTRAL
        unseen = fact("closed", close_reason="expired", nobody_decided=True)
        assert classify(unseen, P).outcome is Outcome.NEUTRAL


class TestScore:
    def test_new_cupid_scores_zero_but_is_not_condemned(self) -> None:
        s = compute_stats([], AbuseContext(), P)
        assert s.score == 0 and s.recommendations == 0
        bad_start = compute_stats(history(0, 5), AbuseContext(), P)
        recovered = compute_stats(history(4, 5, months=2), AbuseContext(), P)
        assert bad_start.score == 0 and recovered.score > 0.10

    def test_single_success_is_not_extraordinary(self) -> None:
        one = compute_stats(history(1, 0), AbuseContext(), P)
        solid = compute_stats(history(9, 6), AbuseContext(), P)
        assert one.score < 0.12 < solid.score

    def test_quality_beats_volume(self) -> None:
        quality = compute_stats(history(8, 12), AbuseContext(), P)  # 20 recommendations, 8 hits
        volume = compute_stats(history(20, 180), AbuseContext(), P)  # 200 recommendations, 20 hits
        assert quality.score > volume.score
        assert volume.connections > quality.connections

    def test_more_evidence_at_same_rate_raises_confidence(self) -> None:
        small = compute_stats(history(2, 3), AbuseContext(), P)
        large = compute_stats(history(20, 30), AbuseContext(), P)
        assert large.score > small.score

    def test_conversations_and_feedback_raise_score(self) -> None:
        plain = [fact() for _ in range(5)] + history(0, 5)
        rich = [
            fact(reciprocal=True, low=Feedback.POSITIVE, high=Feedback.POSITIVE) for _ in range(5)
        ]
        rich += history(0, 5)
        assert (
            compute_stats(rich, AbuseContext(), P).score
            > compute_stats(plain, AbuseContext(), P).score
        )

    def test_pending_and_neutral_do_not_count_as_trials(self) -> None:
        base = history(3, 3)
        noisy = [*base, fact("open"), fact("closed", close_reason="invalidated")]
        a, b = compute_stats(base, AbuseContext(), P), compute_stats(noisy, AbuseContext(), P)
        assert (a.score, a.resolved) == (b.score, b.resolved)
        assert b.recommendations == a.recommendations + 2

    def test_deterministic_and_order_independent(self) -> None:
        facts = history(5, 7, months=3)
        assert compute_stats(facts, AbuseContext(), P) == compute_stats(
            list(reversed(facts)), AbuseContext(), P
        )

    def test_months_and_early_connections(self) -> None:
        facts = history(4, 0, months=3)
        s = compute_stats(facts, AbuseContext(), P)
        assert s.months == 3 and s.early_connections == 4

    def test_bounds(self) -> None:
        mean, low = conservative_score(1000, 1000, P)
        assert 0 <= low <= mean <= 1
        assert conservative_score(0, 0, P)[0] == pytest.approx(0.2)


class TestAbuse:
    def test_close_contact_is_neutralised(self) -> None:
        friend = uuid.uuid4()
        f = fact(members=(friend, uuid.uuid4()))
        s = compute_stats([f], AbuseContext(contacts=frozenset({friend})), P)
        assert s.connections == 0 and s.resolved == 0
        assert [a.kind for a in s.anomalies] == [AnomalyKind.CLOSE_CONTACT]

    def test_reciprocal_credit_is_neutralised(self) -> None:
        ally = uuid.uuid4()
        s = compute_stats(
            [fact(members=(ally, uuid.uuid4()))], AbuseContext(crediting_back=frozenset({ally})), P
        )
        assert s.connections == 0
        assert s.anomalies[0].kind is AnomalyKind.RECIPROCAL_CREDIT

    def test_person_concentration_keeps_earliest(self) -> None:
        hub = uuid.uuid4()
        facts = [fact(members=(hub, uuid.uuid4()), at=T0 + timedelta(days=i)) for i in range(5)]
        s = compute_stats(facts, AbuseContext(), P)
        assert s.connections == P.max_successes_per_person
        assert len(s.anomalies) == 5 - P.max_successes_per_person
        assert {a.kind for a in s.anomalies} == {AnomalyKind.PERSON_CONCENTRATION}

    def test_ring_of_fake_matches_gains_little(self) -> None:
        # 3 accounts recommending each other's matches: every success credits back.
        a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        facts = [fact(members=(b, c)) for _ in range(3)]
        ctx = AbuseContext(contacts=frozenset({b}), crediting_back=frozenset({c}))
        s = compute_stats(facts, ctx, P)
        assert s.connections == 0 and s.score == 0
        _ = a


class TestTiers:
    def test_tiers(self) -> None:
        assert tier_of(0.0, P) is Tier.BUILDING
        assert tier_of(0.10, P) is Tier.GOOD
        assert tier_of(0.30, P) is Tier.EXCELLENT


def test_policy_validation_rejects_inconsistent_values() -> None:
    with pytest.raises(ValueError):
        with_overrides(P, success_base=0.9, conversation_bonus=0.5)
    with pytest.raises(ValueError):
        with_overrides(P, version=" ")
