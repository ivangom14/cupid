"""Partner selection for a seed and ranking of stored pairs for a Cupid (contract §2, §5.2).

All functions are pure and deterministic: the same input and `salt` give the same output.
Every option received is ALREADY compatible; nothing here relaxes a restriction.
"""

import hashlib
from collections.abc import Callable, Sequence
from uuid import UUID

from cupid_api.modules.matchmaking.domain import affinity
from cupid_api.modules.matchmaking.domain.config import BUCKET_KEYS, EngineConfig
from cupid_api.modules.matchmaking.domain.exposure import below_target, exposure_priority
from cupid_api.modules.matchmaking.domain.model import (
    AffinityScore,
    CandidateFacts,
    PairBucket,
    PairCandidate,
    PartnerChoice,
    PartnerOption,
)


def stable_hash(*parts: object) -> int:
    """sha256(part|part|...) as a 64-bit integer (deterministic pseudo-random tiebreak)."""
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _quotas(total: int, mix: dict[str, float]) -> dict[str, int]:
    """Largest-remainder split of `total` by `mix` (ties by fixed bucket order)."""
    raw = {k: total * mix[k] for k in BUCKET_KEYS}
    quotas = {k: int(raw[k]) for k in BUCKET_KEYS}
    rest = total - sum(quotas.values())
    order = sorted(BUCKET_KEYS, key=lambda k: (-(raw[k] - quotas[k]), BUCKET_KEYS.index(k)))
    for k in order[:rest]:
        quotas[k] += 1
    return quotas


def choose_partners(
    seed: CandidateFacts,
    options: Sequence[PartnerOption],
    config: EngineConfig,
    salt: str,
) -> list[PartnerChoice]:
    """Pick up to `pairs_per_seed` distinct partners mixing four buckets (`bucket_mix`):

    * affinity: highest score; moderate: closest to the median score;
    * explore: order by sha256(salt|seed|partner) among ALL options (incl. low affinity);
    * exposure: `exposure_priority` (below target, new profiles, least exposed), then fewest
      active pairs.
    Quotas use largest remainder. A bucket that cannot fill its quota (no options left) cedes
    it to the others in order of weight. Picks are in bucket order: affinity, exposure,
    moderate, explore. Never duplicates a partner.
    """
    unique: dict[UUID, PartnerOption] = {}
    for opt in options:
        if opt.facts.account_id != seed.account_id:
            unique.setdefault(opt.facts.account_id, opt)
    if not unique:
        return []
    scored: dict[UUID, AffinityScore] = {
        pid: affinity.score(affinity.signals(seed, o.facts, o.distance_km), config)
        for pid, o in unique.items()
    }

    def tie(pid: UUID) -> int:
        return stable_hash(salt, seed.account_id, pid)

    ids = sorted(unique, key=str)
    by_score = sorted(ids, key=lambda p: (-scored[p].total, tie(p)))
    median = by_score[len(by_score) // 2]
    mid = scored[median].total
    orderings: dict[str, list[UUID]] = {
        "affinity": by_score,
        "moderate": sorted(ids, key=lambda p: (abs(scored[p].total - mid), tie(p))),
        "explore": sorted(ids, key=tie),
        "exposure": sorted(
            ids,
            key=lambda p: (
                *exposure_priority(unique[p].exposure, unique[p].is_new, config),
                unique[p].active_pairs,
                tie(p),
            ),
        ),
    }
    total = min(config.pairs_per_seed, len(unique))
    quotas = _quotas(total, config.bucket_mix)
    chosen: list[PartnerChoice] = []
    taken: set[UUID] = set()

    def take(bucket: str, count: int) -> int:
        got = 0
        for pid in orderings[bucket]:
            if got >= count:
                break
            if pid in taken:
                continue
            taken.add(pid)
            chosen.append(PartnerChoice(unique[pid], PairBucket(bucket), scored[pid]))
            got += 1
        return got

    for bucket in ("affinity", "exposure", "moderate", "explore"):
        take(bucket, quotas[bucket])
    missing = total - len(chosen)
    by_weight = sorted(BUCKET_KEYS, key=lambda k: (-config.bucket_mix[k], BUCKET_KEYS.index(k)))
    while missing > 0:
        progressed = False
        for bucket in by_weight:
            if missing > 0 and take(bucket, 1):
                missing -= 1
                progressed = True
        if not progressed:
            break
    return chosen


def rank_for_cupid(
    candidates: Sequence[PairCandidate],
    config: EngineConfig,
    cupid_id: UUID,
    salt: str,
) -> list[PairCandidate]:
    """Order stored pairs for a Cupid; excludes pairs that contain the Cupid.

    Key (ascending): (0 if any member is below `min_views_target_per_period` else 1,
    least-exposed member's count while below target, -evaluation_priority, 0 if any member is
    new else 1, `assigned_count`, -score, sha256(salt|cupid|pair)). So under-exposed people come
    first and, among equally exposed ones, pairs whose community evaluation is in progress or
    close to a decision (Phase 6): the priority is only a tie-break WITHIN an exposure level,
    never above it (the simulation showed otherwise leaves pairs unseen and worsens the Gini).
    Then new profiles, pairs seen the least and higher affinity; ties are deterministic. The hard
    cap on exposure and the diversity rule are applied by the caller.
    """

    def key(c: PairCandidate) -> tuple[int, int, int, int, int, int, int]:
        low_exp = min(c.member_exposures)
        group = 0 if any(below_target(e, config) for e in c.member_exposures) else 1
        return (
            group,
            low_exp if group == 0 else 0,
            -c.evaluation_priority,
            0 if any(c.member_is_new) else 1,
            c.assigned_count,
            -c.score,
            stable_hash(salt, cupid_id, c.pair_id),
        )

    key_fn: Callable[[PairCandidate], tuple[int, int, int, int, int, int, int]] = key
    eligible = [c for c in candidates if cupid_id not in (c.account_low, c.account_high)]
    return sorted(eligible, key=key_fn)
