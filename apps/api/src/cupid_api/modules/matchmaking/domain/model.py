"""Value objects of the matchmaking engine (Phase 5, contract §2). Pure Python, no framework.

Written by the orchestrator as the shared interface between the domain (subagent A) and the
persistence/API layer (subagent B). Behaviour lives in the sibling modules:
`compatibility.py`, `affinity.py`, `selection.py`, `exposure.py`, `sparks.py`, `config.py`.
"""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from uuid import UUID

from cupid_api.modules.profiles.domain.catalog import Gender, InterestId, LifestyleId, TraitId


@dataclass(frozen=True, slots=True)
class CandidateFacts:
    """What the engine knows about one ELIGIBLE seeking person (from profiles + identity).

    PRIVATE/sensitive (gender, preferences, birth date, locality): never leaves the server.
    `accepted_genders` is empty when `any_gender` is True; an empty list with `any_gender=False`
    accepts nobody (never «anyone»).
    """

    account_id: UUID
    gender: Gender
    birth_date: date
    any_gender: bool
    accepted_genders: frozenset[Gender]
    age_min: int
    age_max: int
    max_distance_km: int
    locality_id: str
    interests: frozenset[InterestId] = frozenset()
    lifestyle: frozenset[LifestyleId] = frozenset()
    traits: frozenset[TraitId] = frozenset()
    profile_version: int = 1
    preferences_version: int = 1


class IncompatibilityReason(StrEnum):
    """Internal only (invalidation reasons, tests, stats). NEVER shown to anyone."""

    SAME_PERSON = "same_person"
    GENDER_REJECTED_BY_FIRST = "gender_rejected_by_first"  # first does not accept second's gender
    GENDER_REJECTED_BY_SECOND = "gender_rejected_by_second"
    AGE_REJECTED_BY_FIRST = "age_rejected_by_first"  # second's age outside first's range
    AGE_REJECTED_BY_SECOND = "age_rejected_by_second"
    DISTANCE_REJECTED_BY_FIRST = "distance_rejected_by_first"
    DISTANCE_REJECTED_BY_SECOND = "distance_rejected_by_second"
    LOCATION_UNKNOWN = "location_unknown"


@dataclass(frozen=True, slots=True)
class Compatibility:
    ok: bool
    reasons: tuple[IncompatibilityReason, ...] = ()


@dataclass(frozen=True, slots=True)
class AffinitySignals:
    """Structured, declared, non-sensitive overlaps between two people (inputs of the score)."""

    shared_interests: frozenset[InterestId]
    shared_lifestyle: frozenset[LifestyleId]
    shared_traits: frozenset[TraitId]
    distance_km: float
    # Sizes of each side's lists: used to normalise WITHOUT penalising short profiles.
    # min(max_distance) of both people: proximity = 1 - distance / limit.
    distance_limit_km: float = 0.0
    interests_sizes: tuple[int, int] = (0, 0)
    lifestyle_sizes: tuple[int, int] = (0, 0)
    traits_sizes: tuple[int, int] = (0, 0)


@dataclass(frozen=True, slots=True)
class AffinityScore:
    """Internal prioritisation score (0-1000). Never a probability; never shown to users."""

    total: int
    components: dict[str, int] = field(default_factory=dict)
    formula_version: str = ""


class PairBucket(StrEnum):
    """Why the generator picked a pair (diversity of the mix; stored for stats/explainability)."""

    AFFINITY = "affinity"  # high affinity
    MODERATE = "moderate"  # middle of the affinity distribution
    EXPLORE = "explore"  # deterministic pseudo-random among ALL compatible, incl. low affinity
    EXPOSURE = "exposure"  # partner with the least exposure / fewest active pairs


@dataclass(frozen=True, slots=True)
class PartnerOption:
    """A compatible partner found for a seed, with the data the selection needs."""

    facts: CandidateFacts
    distance_km: float
    active_pairs: int  # partner's current active pairs
    exposure: int  # partner's assignments in the current exposure period
    is_new: bool = False  # joined the pool recently (new profiles must not stay invisible)


@dataclass(frozen=True, slots=True)
class PartnerChoice:
    option: PartnerOption
    bucket: PairBucket
    score: AffinityScore


class SparkKind(StrEnum):
    INTEREST = "interest"
    LIFESTYLE = "lifestyle"
    TRAIT = "trait"
    NEARBY = "nearby"


@dataclass(frozen=True, slots=True)
class Spark:
    """«Chispas en común»: only real, declared coincidences of BOTH people."""

    kind: SparkKind
    id: str | None  # catalog id (None for `nearby`)
    label: str  # Spanish label from the catalog


@dataclass(frozen=True, slots=True)
class PairCandidate:
    """A stored active pair as seen by `rank_for_cupid` (B fills it from SQL + exposure rows)."""

    pair_id: UUID
    account_low: UUID
    account_high: UUID
    score: int
    assigned_count: int
    member_exposures: tuple[int, int] = (0, 0)  # (low, high) assignments in the current period
    member_is_new: tuple[bool, bool] = (False, False)
    # Phase 6 (0..3, `evaluations.domain.support.assignment_priority`): evaluations in progress or
    # close to a decision. A tiebreak-level hint, never a way around a restriction or a cap.
    evaluation_priority: int = 0
