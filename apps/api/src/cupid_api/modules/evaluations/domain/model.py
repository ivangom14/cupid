"""Domain types of community evaluations (Phase 6, contract §2; ADR 0017/0018).

Pure values: no database, no I/O. A `fit` («¡Flechazo!») is a Cupid's opinion that two people could
get on; it is NEVER a match. Support states describe how much information the community has given
about a pair in the current cycle; they are not probabilities of romantic success.
"""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any


class Decision(StrEnum):
    FIT = "fit"  # «¡Flechazo!»
    NO_FIT = "no_fit"  # «No encajan»


class SupportState(StrEnum):
    PENDING = "pending"  # no valid evaluation yet in this cycle
    COLLECTING = "collecting"  # some evaluations, not enough information to decide
    SUPPORTED = "supported"  # enough community support (Phase 7 may consider it)
    NOT_SUPPORTED = "not_supported"  # clearly below the threshold: stop asking in this cycle
    INCONCLUSIVE = "inconclusive"  # max evaluations reached without a decision


DECIDED_STATES = frozenset(
    {SupportState.SUPPORTED, SupportState.NOT_SUPPORTED, SupportState.INCONCLUSIVE}
)


class CycleStatus(StrEnum):
    OPEN = "open"  # the pair's current cycle
    SUPERSEDED = "superseded"  # closed by a material change (history)
    EXPIRED = "expired"  # closed by age (history)


@dataclass(frozen=True, slots=True)
class SupportCounts:
    fits: int = 0
    no_fits: int = 0

    @property
    def n(self) -> int:
        return self.fits + self.no_fits


@dataclass(frozen=True, slots=True)
class SupportDecision:
    state: SupportState
    confidence: int  # round(1000 * Wilson lower bound); internal, never shown in the app
    lower: float
    upper: float


@dataclass(frozen=True, slots=True)
class VoteEvent:
    id: uuid.UUID
    at: datetime
    decision: Decision
    valid: bool = True


@dataclass(frozen=True, slots=True)
class CycleAggregate:
    counts: SupportCounts
    state: SupportState
    confidence: int
    first_vote_at: datetime | None = None
    last_vote_at: datetime | None = None
    supported_at: datetime | None = None
    decided_at: datetime | None = None


EMPTY_AGGREGATE = CycleAggregate(SupportCounts(), SupportState.PENDING, 0)


@dataclass(frozen=True, slots=True)
class PresentationFacts:
    """What Cupids see of ONE member (raw, server side only; turned into a hashed fingerprint)."""

    photo_ids: tuple[str, ...]  # ready photos, in display order (position 0 = main photo)
    bio: str
    tags: frozenset[str]  # interest, lifestyle and trait ids
    prompts: tuple[str, ...]  # prompt answers (text)
    locality_id: str | None


@dataclass(frozen=True, slots=True)
class Fingerprint:
    """Hashed presentation of one member: ids and truncated hashes only, never text."""

    photo_ids: tuple[str, ...]
    bio: frozenset[str]
    tags: frozenset[str]
    prompts: frozenset[str]
    locality_id: str | None

    def to_json(self) -> dict[str, Any]:
        return {
            "photos": list(self.photo_ids),
            "bio": sorted(self.bio),
            "tags": sorted(self.tags),
            "prompts": sorted(self.prompts),
            "locality": self.locality_id,
        }

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> "Fingerprint":
        return cls(
            photo_ids=tuple(str(x) for x in raw.get("photos", [])),
            bio=frozenset(str(x) for x in raw.get("bio", [])),
            tags=frozenset(str(x) for x in raw.get("tags", [])),
            prompts=frozenset(str(x) for x in raw.get("prompts", [])),
            locality_id=raw.get("locality"),
        )

    def dumps(self) -> str:
        return json.dumps(self.to_json(), sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True, slots=True)
class CycleInfo:
    cycle: int
    opened_at: datetime
    votes: int  # valid + invalidated votes of the cycle
    material_change_at: datetime | None
    status: CycleStatus = CycleStatus.OPEN


@dataclass(frozen=True, slots=True)
class NewCycleVerdict:
    due: bool
    reason: str | None = None  # 'material_change' | 'expired'
    close_status: CycleStatus | None = None  # status for the closing cycle
