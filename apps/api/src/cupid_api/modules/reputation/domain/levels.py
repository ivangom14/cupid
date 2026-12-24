"""Levels with hysteresis (ADR 0025 §5). Pure.

* The target level is the highest one whose requirements are all met.
* Promotion is immediate.
* Demotion is never caused by inactivity (nothing decays). It only happens when the CURRENT level
  stops holding — a requirement unmet, or the score below its threshold minus `demotion_margin` —
  for `demotion_grace_days` in a row. A single bad week is absorbed; a sustained decline is not.
* Thresholds live in the policy: changing them re-levels everybody on the next recompute without
  touching any account by hand (badges already granted are kept, ADR 0025 §6).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from cupid_api.modules.reputation.domain.policy import LevelRule, ReputationPolicy
from cupid_api.modules.reputation.domain.scoring import ReputationStats
from cupid_api.modules.reputation.domain.vocabulary import HIDDEN_REQUIREMENTS, LevelId, Requirement


@dataclass(frozen=True, slots=True)
class LevelState:
    level: LevelId
    since: datetime
    below_since: datetime | None = None  # first moment the current level stopped holding
    sustained_since: datetime | None = None  # continuously at or above `sustain_level` since


@dataclass(frozen=True, slots=True)
class RequirementProgress:
    requirement: Requirement
    current: int | None  # None for hidden requirements
    target: int | None
    met: bool
    fraction: float  # 0..1, overall progress bar only; hidden requirements are 0 or 1 (C-01)


def _values(stats: ReputationStats) -> dict[Requirement, float]:
    return {
        Requirement.RECOMMENDATIONS: stats.recommendations,
        Requirement.CONNECTIONS: stats.connections,
        Requirement.MONTHS: stats.months,
        Requirement.QUALITY: stats.score,
        Requirement.CONVERSATIONS: stats.reciprocal,
    }


def _targets(rule: LevelRule) -> dict[Requirement, float]:
    return {
        Requirement.RECOMMENDATIONS: rule.min_recommendations,
        Requirement.CONNECTIONS: rule.min_connections,
        Requirement.MONTHS: rule.min_months,
        Requirement.QUALITY: rule.min_score,
        Requirement.CONVERSATIONS: rule.min_conversations,
    }


def requirements_of(rule: LevelRule, stats: ReputationStats) -> list[RequirementProgress]:
    """Only the requirements the level actually has (target > 0), in a stable order."""
    values = _values(stats)
    out: list[RequirementProgress] = []
    for req, target in _targets(rule).items():
        if target <= 0:
            continue
        value = values[req]
        met = value >= target
        hidden = req in HIDDEN_REQUIREMENTS
        out.append(
            RequirementProgress(
                requirement=req,
                current=None if hidden else int(value),
                target=None if hidden else int(target),
                met=met,
                # Hidden requirements must not leak through the bar: a continuous fraction would
                # reveal each new reciprocal conversation or approximate the score (ADR §3/§9).
                fraction=1.0 if met else (0.0 if hidden else max(0.0, min(1.0, value / target))),
            )
        )
    return out


def meets(rule: LevelRule, stats: ReputationStats, *, score_margin: float = 0.0) -> bool:
    return (
        stats.recommendations >= rule.min_recommendations
        and stats.connections >= rule.min_connections
        and stats.months >= rule.min_months
        and stats.score >= rule.min_score - score_margin
        and stats.reciprocal >= rule.min_conversations
    )


def target_level(stats: ReputationStats, policy: ReputationPolicy) -> LevelId:
    best = LevelId.NEW
    for rule in policy.levels:
        if meets(rule, stats):
            best = rule.level
        else:
            break  # levels are cumulative: a gap stops the climb
    return best


def next_state(
    stats: ReputationStats,
    current: LevelState | None,
    now: datetime,
    policy: ReputationPolicy,
) -> LevelState:
    target = target_level(stats, policy)
    if current is None:
        new = LevelState(level=target, since=now)
    elif target >= current.level:
        new = (
            LevelState(level=target, since=now, sustained_since=current.sustained_since)
            if target > current.level
            else LevelState(current.level, current.since, None, current.sustained_since)
        )
    else:
        holds = meets(policy.rule(current.level), stats, score_margin=policy.demotion_margin)
        if holds:
            new = LevelState(current.level, current.since, None, current.sustained_since)
        else:
            below = current.below_since or now
            if now - below >= timedelta(days=policy.demotion_grace_days):
                new = LevelState(level=target, since=now, sustained_since=current.sustained_since)
            else:
                new = LevelState(current.level, current.since, below, current.sustained_since)
    sustained = (new.sustained_since or now) if new.level >= policy.sustain_level else None
    return LevelState(new.level, new.since, new.below_since, sustained)


def next_level(level: LevelId) -> LevelId | None:
    return LevelId(level + 1) if level < max(LevelId) else None


def progress_to_next(
    level: LevelId, stats: ReputationStats, policy: ReputationPolicy
) -> tuple[LevelId | None, list[RequirementProgress], float]:
    """(next level, its requirements, overall fraction 0..1). At the top: (None, [], 1.0)."""
    nxt = next_level(level)
    if nxt is None:
        return None, [], 1.0
    reqs = requirements_of(policy.rule(nxt), stats)
    if not reqs:
        return nxt, [], 1.0
    fraction = sum(r.fraction for r in reqs) / len(reqs)
    return nxt, reqs, round(round(fraction * 20) / 20, 2)  # 5 % steps: no false precision
