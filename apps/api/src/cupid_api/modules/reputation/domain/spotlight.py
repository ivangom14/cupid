"""Rewards policy `rwd-1` and the pure selection of the «Descubrir Cupidos» spaces (ADR 0026 §5).

Visibility is a separate space: it never touches compatibility, candidate pairs, recommendations,
«Para ti», the ranking order or anybody's preferences. A visibility reward only makes a Cupid
*eligible* for a bounded, rotating set of slots; it never guarantees appearing.

Distribution (all values below; changing ANY of them requires a new `version`):
* Runs are materialised every `refresh_hours` (everybody sees the same run; each viewer gets its
  own stable order, so slot 1 is not always the same person).
* Each section has a fixed number of slots. Candidates are taken in rotation order: whoever was
  featured least recently first (never featured = first), ties broken by a hash of the handle and
  the run (no permanent advantage for anybody).
* Caps: at most `max_runs_per_week` appearances per Cupid in any 7 days, never in two consecutive
  runs when others are waiting (this beats diversity), and in «Cupidos destacados» at most
  `max_share_per_level` of the slots for the same level among the rested candidates (diversity:
  not only the top level; slots are never left empty for it).
* A Cupid appears in at most one section per run («Cupidos destacados» first).
"""

import hashlib
import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from math import ceil

from cupid_api.modules.reputation.domain.vocabulary import LevelId

POLICY_VERSION = "rwd-1"


class SpotlightSection(StrEnum):
    FEATURED = "featured"  # «Cupidos destacados»
    RISING = "rising"  # «Nuevos Cupidos con potencial»


@dataclass(frozen=True, slots=True)
class RewardsPolicy:
    version: str = POLICY_VERSION
    refresh_hours: int = 6
    featured_slots: int = 8
    rising_slots: int = 4
    max_runs_per_week: int = 7  # ≈ 25 % of the runs of a week at the default refresh
    max_share_per_level: float = 0.5
    fraud_cooldown_days: int = 90  # no new rewards after a revocation for fraud
    celebrate_days: int = 30  # unseen unlocks older than this are not celebrated
    history_max_page_size: int = 50
    run_retention_days: int = 35
    seen_batch_max: int = 20


def validate_rewards_policy(p: RewardsPolicy) -> RewardsPolicy:
    checks = [
        bool(p.version.strip()),
        1 <= p.refresh_hours <= 168,
        1 <= p.featured_slots <= 24 and 1 <= p.rising_slots <= 24,
        p.max_runs_per_week >= 1,
        0 < p.max_share_per_level <= 1,
        p.fraud_cooldown_days >= 0 and p.celebrate_days >= 1,
        1 <= p.history_max_page_size <= 100,
        p.run_retention_days >= 8,  # the weekly cap reads the last 7 days of runs
        1 <= p.seen_batch_max <= 100,
    ]
    if not all(checks):
        raise ValueError("invalid rewards policy")
    return p


def load_rewards_policy() -> RewardsPolicy:
    return validate_rewards_policy(RewardsPolicy())


def with_overrides(p: RewardsPolicy, **changes: object) -> RewardsPolicy:
    """Tests and tools only: a modified copy (callers must also change `version`)."""
    return validate_rewards_policy(replace(p, **changes))  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class SpotlightCandidate:
    account_id: uuid.UUID
    handle: uuid.UUID
    level: LevelId
    sections: frozenset[SpotlightSection]  # from active visibility rewards
    last_featured_at: datetime | None  # last run they appeared in (any section)
    runs_last_week: int  # appearances in the last 7 days
    in_previous_run: bool


@dataclass(frozen=True, slots=True)
class SpotlightPick:
    candidate: SpotlightCandidate
    section: SpotlightSection
    slot: int  # 1-based, rotation order inside the section


def _tiebreak(handle: uuid.UUID, seed: str) -> bytes:
    return hashlib.sha256(f"{seed}:{handle}".encode()).digest()


def rotation_key(c: SpotlightCandidate, seed: str) -> tuple[int, float, bytes]:
    never = c.last_featured_at is None
    at = 0.0 if c.last_featured_at is None else c.last_featured_at.timestamp()
    return (0 if never else 1, at, _tiebreak(c.handle, seed))


def select(
    candidates: list[SpotlightCandidate], policy: RewardsPolicy, seed: str
) -> list[SpotlightPick]:
    """Deterministic for the same input and seed (the run's timestamp)."""
    picked: set[uuid.UUID] = set()
    out: list[SpotlightPick] = []
    under_cap = [c for c in candidates if c.runs_last_week < policy.max_runs_per_week]
    for section, slots in (
        (SpotlightSection.FEATURED, policy.featured_slots),
        (SpotlightSection.RISING, policy.rising_slots),
    ):
        pool = sorted(
            (c for c in under_cap if section in c.sections and c.account_id not in picked),
            key=lambda c: rotation_key(c, seed),
        )
        # Priority: (1) rested candidates, with the per-level diversity cap; (2) rested ones
        # beyond the cap; (3) only then those of the previous run. «Not twice in a row while
        # somebody else is waiting» beats diversity, and diversity never leaves slots empty.
        rested = [c for c in pool if not c.in_previous_run]
        repeaters = [c for c in pool if c.in_previous_run]
        per_level_cap = ceil(slots * policy.max_share_per_level)
        per_level: dict[LevelId, int] = {}
        chosen: list[SpotlightCandidate] = []
        for c in rested:
            if len(chosen) == slots:
                break
            if section == SpotlightSection.FEATURED and per_level.get(c.level, 0) >= per_level_cap:
                continue
            chosen.append(c)
            per_level[c.level] = per_level.get(c.level, 0) + 1
        for c in rested + repeaters:
            if len(chosen) == slots:
                break
            if c not in chosen:
                chosen.append(c)
        for slot, c in enumerate(chosen, start=1):
            picked.add(c.account_id)
            out.append(SpotlightPick(c, section, slot))
    return out


def viewer_order(handles: list[uuid.UUID], viewer: uuid.UUID, run_id: int) -> list[uuid.UUID]:
    """A stable per-viewer order inside a section, so the first slot rotates between viewers."""
    return sorted(handles, key=lambda h: _tiebreak(h, f"{viewer}:{run_id}"))


load_rewards_policy()
