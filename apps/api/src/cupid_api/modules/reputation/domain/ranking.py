"""Ranking rules (ADR 0025 §7). Pure.

* Eligibility: opted in, level >= `ranking_min_level`, enough counted results, not frozen, not on
  anti-abuse hold, account active with the Cupid role and no restriction that removes `evaluate`
  (checked by the caller with the safety policy).
* Order: score BAND (width `ranking_band_width`) descending — a tiny change of the internal score
  does not reshuffle anybody —, then who reached that band first (incumbency, stability), then a
  stable hash of the public handle (no information, never the account id).
* Equal band ⇒ same position (standard competition ranking: 1, 2, 2, 4).
* Fewer than `ranking_min_entries` eligible Cupids ⇒ no ranking at all.
"""

import hashlib
import math
import uuid
from dataclasses import dataclass
from datetime import datetime

from cupid_api.modules.reputation.domain.policy import ReputationPolicy
from cupid_api.modules.reputation.domain.vocabulary import LevelId


@dataclass(frozen=True, slots=True)
class RankingCandidate:
    account_id: uuid.UUID
    handle: uuid.UUID
    band: int
    band_since: datetime
    level: LevelId


@dataclass(frozen=True, slots=True)
class RankedEntry:
    candidate: RankingCandidate
    position: int


def band_of(score: float, policy: ReputationPolicy) -> int:
    return math.floor(score / policy.ranking_band_width + 1e-9)


def eligible(
    *,
    opted_in: bool,
    level: LevelId,
    resolved: int,
    frozen: bool,
    on_hold: bool,
    policy: ReputationPolicy,
) -> bool:
    return (
        opted_in
        and not frozen
        and not on_hold
        and level >= policy.ranking_min_level
        and resolved >= policy.ranking_min_resolved
    )


def missing_for_ranking(*, level: LevelId, resolved: int, policy: ReputationPolicy) -> list[str]:
    """What the Cupid still lacks (shown to themselves only): 'level' and/or 'results'."""
    missing: list[str] = []
    if level < policy.ranking_min_level:
        missing.append("level")
    if resolved < policy.ranking_min_resolved:
        missing.append("results")
    return missing


def _tiebreak(handle: uuid.UUID) -> str:
    return hashlib.sha256(handle.bytes).hexdigest()


def rank(candidates: list[RankingCandidate], policy: ReputationPolicy) -> list[RankedEntry]:
    if len(candidates) < policy.ranking_min_entries:
        return []
    ordered = sorted(
        candidates, key=lambda c: (-c.band, c.band_since.timestamp(), _tiebreak(c.handle))
    )
    out: list[RankedEntry] = []
    position = 0
    previous_band: int | None = None
    for index, c in enumerate(ordered, start=1):
        if c.band != previous_band:
            position = index
            previous_band = c.band
        out.append(RankedEntry(c, position))
    return out


def position_delta(previous: int | None, current: int) -> int | None:
    """Positive = climbed. None = no reliable previous position (new in the ranking)."""
    return None if previous is None else previous - current
