"""Levels (hysteresis), badges and ranking rules (ADR 0025 §5-§7)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from cupid_api.modules.reputation.domain import badges, levels, messages, ranking
from cupid_api.modules.reputation.domain.levels import LevelState
from cupid_api.modules.reputation.domain.policy import load_reputation_policy
from cupid_api.modules.reputation.domain.scoring import ReputationStats
from cupid_api.modules.reputation.domain.vocabulary import (
    LevelId,
    MessageKey,
    Metric,
    Requirement,
    Trend,
)

P = load_reputation_policy()
NOW = datetime(2026, 6, 1, tzinfo=UTC)


def stats(**kw: object) -> ReputationStats:
    return ReputationStats(**kw)  # type: ignore[arg-type]


EXPERT = stats(recommendations=12, connections=5, months=2, score=0.16, resolved=12)


class TestLevels:
    def test_new_cupid(self) -> None:
        assert levels.target_level(stats(), P) is LevelId.NEW

    def test_single_match_does_not_jump(self) -> None:
        s = stats(recommendations=1, connections=1, score=0.105, resolved=1, months=1)
        assert levels.target_level(s, P) is LevelId.NEW

    def test_volume_without_quality_stays_low(self) -> None:
        s = stats(recommendations=200, connections=20, months=8, score=0.054, resolved=200)
        assert levels.target_level(s, P) is LevelId.APPRENTICE

    def test_expert_and_cumulative(self) -> None:
        assert levels.target_level(EXPERT, P) is LevelId.EXPERT
        no_months = stats(recommendations=12, connections=5, months=1, score=0.16)
        assert levels.target_level(no_months, P) is LevelId.NOTABLE

    def test_promotion_is_immediate(self) -> None:
        start = LevelState(LevelId.NOTABLE, NOW - timedelta(days=40))
        s = levels.next_state(EXPERT, start, NOW, P)
        assert s.level is LevelId.EXPERT and s.since == NOW

    def test_small_dip_within_margin_keeps_level(self) -> None:
        cur = LevelState(LevelId.EXPERT, NOW - timedelta(days=100))
        dip = stats(recommendations=12, connections=5, months=2, score=0.14)  # 0.15 - 0.02 < 0.14
        s = levels.next_state(dip, cur, NOW, P)
        assert s.level is LevelId.EXPERT and s.below_since is None

    def test_sustained_decline_demotes_after_grace(self) -> None:
        cur = LevelState(LevelId.EXPERT, NOW - timedelta(days=100))
        bad = stats(recommendations=30, connections=5, months=2, score=0.11)
        first = levels.next_state(bad, cur, NOW, P)
        assert first.level is LevelId.EXPERT and first.below_since == NOW
        later = levels.next_state(bad, first, NOW + timedelta(days=P.demotion_grace_days - 1), P)
        assert later.level is LevelId.EXPERT
        done = levels.next_state(bad, later, NOW + timedelta(days=P.demotion_grace_days), P)
        assert done.level is LevelId.NOTABLE and done.below_since is None

    def test_recovery_during_grace_resets_timer(self) -> None:
        cur = LevelState(LevelId.EXPERT, NOW, below_since=NOW - timedelta(days=10))
        s = levels.next_state(EXPERT, cur, NOW, P)
        assert s.below_since is None and s.level is LevelId.EXPERT

    def test_inactivity_never_demotes(self) -> None:
        cur = LevelState(LevelId.EXPERT, NOW - timedelta(days=400))
        s = levels.next_state(EXPERT, cur, NOW + timedelta(days=365), P)
        assert s.level is LevelId.EXPERT

    def test_sustained_since_tracks_notable_or_above(self) -> None:
        s = levels.next_state(EXPERT, None, NOW, P)
        assert s.sustained_since == NOW
        s2 = levels.next_state(stats(), LevelState(LevelId.NEW, NOW), NOW, P)
        assert s2.sustained_since is None

    def test_progress_hides_private_requirements(self) -> None:
        nxt, reqs, fraction = levels.progress_to_next(LevelId.EXPERT, EXPERT, P)
        assert nxt is LevelId.TRUSTED
        by = {r.requirement: r for r in reqs}
        assert by[Requirement.QUALITY].current is None and by[Requirement.QUALITY].target is None
        assert by[Requirement.CONVERSATIONS].current is None
        assert by[Requirement.CONNECTIONS].current == 5 and by[Requirement.CONNECTIONS].target == 8
        assert 0 <= fraction < 1 and (fraction * 20) == pytest.approx(round(fraction * 20))

    def test_top_level_has_no_next(self) -> None:
        assert levels.progress_to_next(LevelId.REFERENCE, EXPERT, P) == (None, [], 1.0)


class TestBadges:
    def test_catalog_is_valid_and_stable(self) -> None:
        badges.validate_catalog()
        assert len(badges.CATALOG) >= 10
        for b in badges.CATALOG:
            assert b.name and b.description and b.how_to and b.requires

    def test_no_badge_for_raw_activity(self) -> None:
        metrics = badges.metrics_of(stats(recommendations=500), None, NOW)
        assert badges.earned_now(metrics) == []

    def test_first_connection(self) -> None:
        metrics = badges.metrics_of(stats(connections=1, recommendations=1), None, NOW)
        assert badges.earned_now(metrics) == ["first_connection"]

    def test_trajectory_needs_90_days(self) -> None:
        lvl = LevelState(LevelId.NOTABLE, NOW, sustained_since=NOW - timedelta(days=89))
        assert "trajectory" not in badges.earned_now(badges.metrics_of(stats(), lvl, NOW))
        lvl90 = LevelState(LevelId.NOTABLE, NOW, sustained_since=NOW - timedelta(days=90))
        assert "trajectory" in badges.earned_now(badges.metrics_of(stats(), lvl90, NOW))

    def test_hidden_metrics_report_no_progress(self) -> None:
        metrics = badges.metrics_of(stats(reciprocal=2), None, NOW)
        assert badges.visible_progress(badges.BY_ID["connector"], metrics) is None
        assert (
            badges.visible_progress(
                badges.BY_ID["five_connections"], {**metrics, Metric.CONNECTIONS: 4}
            )
            == 0.8
        )

    def test_featured_rarest_first(self) -> None:
        assert badges.featured(
            ["first_connection", "excellent_judgement", "steady", "ghost"], 2
        ) == [
            "excellent_judgement",
            "steady",
        ]


class TestMessages:
    def test_keys(self) -> None:
        m = badges.metrics_of(stats(), None, NOW)
        assert (
            messages.message_for(stats(), m, set(), frozen=True, now=NOW, policy=P)
            is MessageKey.PAUSED
        )
        assert (
            messages.message_for(stats(), m, set(), frozen=False, now=NOW, policy=P)
            is MessageKey.GETTING_STARTED
        )
        near = stats(recommendations=10, connections=4)
        mn = badges.metrics_of(near, None, NOW)
        assert (
            messages.message_for(near, mn, {"first_connection"}, frozen=False, now=NOW, policy=P)
            is MessageKey.NEAR_BADGE
        )
        growing = stats(
            recommendations=3, connections=1, last_connection_at=NOW - timedelta(days=3)
        )
        mg = badges.metrics_of(growing, None, NOW)
        assert (
            messages.message_for(growing, mg, {"first_connection"}, frozen=False, now=NOW, policy=P)
            is MessageKey.CONNECTIONS_GROWING
        )

    def test_trend(self) -> None:
        assert messages.trend_of(5, None) is None
        assert messages.trend_of(5, 4) is Trend.RISING
        assert messages.trend_of(4, 4) is Trend.STEADY
        assert messages.trend_of(3, 4) is Trend.FALLING


def cand(band: int, since_days: int) -> ranking.RankingCandidate:
    return ranking.RankingCandidate(
        uuid.uuid4(), uuid.uuid4(), band, NOW - timedelta(days=since_days), LevelId.EXPERT
    )


class TestRanking:
    def test_too_few_entries_means_no_ranking(self) -> None:
        assert ranking.rank([cand(10, 1) for _ in range(P.ranking_min_entries - 1)], P) == []

    def test_competition_positions_and_incumbency(self) -> None:
        a, b, c, d, e = cand(12, 1), cand(10, 30), cand(10, 2), cand(9, 5), cand(8, 1)
        out = ranking.rank([e, d, c, b, a], P)
        assert [(r.candidate, r.position) for r in out] == [(a, 1), (b, 2), (c, 2), (d, 4), (e, 5)]

    def test_order_is_deterministic(self) -> None:
        cs = [cand(10, 3) for _ in range(6)]
        assert ranking.rank(cs, P) == ranking.rank(list(reversed(cs)), P)

    def test_band_absorbs_tiny_changes(self) -> None:
        assert ranking.band_of(0.201, P) == ranking.band_of(0.219, P)
        assert ranking.band_of(0.20, P) == 10

    def test_eligibility(self) -> None:
        ok = dict(opted_in=True, level=LevelId.NOTABLE, resolved=10, frozen=False, on_hold=False)
        assert ranking.eligible(**ok, policy=P)  # type: ignore[arg-type]
        for change in (
            {"opted_in": False},
            {"level": LevelId.APPRENTICE},
            {"resolved": 9},
            {"frozen": True},
            {"on_hold": True},
        ):
            assert not ranking.eligible(**{**ok, **change}, policy=P)  # type: ignore[arg-type]
        assert ranking.missing_for_ranking(level=LevelId.NEW, resolved=0, policy=P) == [
            "level",
            "results",
        ]

    def test_delta(self) -> None:
        assert ranking.position_delta(None, 3) is None
        assert ranking.position_delta(5, 3) == 2


def test_hidden_requirements_do_not_move_the_progress_bar() -> None:
    """C-01: conversations/quality contribute only met (1) or unmet (0) to the overall fraction."""
    from cupid_api.modules.reputation.domain.levels import progress_to_next

    P = load_reputation_policy()
    from cupid_api.modules.reputation.domain.vocabulary import LevelId

    rule = P.rule(LevelId(5))
    fractions: set[float] = set()
    for conv in range(rule.min_conversations):
        st = stats(
            recommendations=rule.min_recommendations,
            connections=rule.min_connections,
            months=rule.min_months,
            score=rule.min_score + 0.05,
            reciprocal=conv,
        )
        fractions.add(progress_to_next(LevelId(4), st, P)[2])
    assert len(fractions) == 1
