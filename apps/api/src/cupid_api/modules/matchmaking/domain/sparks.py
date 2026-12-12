"""«Chispas en común»: only real declared coincidences of both people (contract §2)."""

from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Protocol

from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG
from cupid_api.modules.matchmaking.domain.model import Spark, SparkKind
from cupid_api.modules.profiles.domain.catalog import (
    INTEREST_LABELS,
    LIFESTYLE_LABELS,
    TRAIT_LABELS,
    InterestId,
    LifestyleId,
    TraitId,
)

MAX_SPARKS = 4
NEARBY_LABEL = "Viven cerca"


class HasLists(Protocol):
    """Anything with the three declared lists (CandidateFacts, a public profile view, ...)."""

    @property
    def interests(self) -> Collection[InterestId]: ...
    @property
    def lifestyle(self) -> Collection[LifestyleId]: ...
    @property
    def traits(self) -> Collection[TraitId]: ...


@dataclass(frozen=True, slots=True)
class SparkLabels:
    interests: dict[InterestId, str] = field(default_factory=lambda: dict(INTEREST_LABELS))
    lifestyle: dict[LifestyleId, str] = field(default_factory=lambda: dict(LIFESTYLE_LABELS))
    traits: dict[TraitId, str] = field(default_factory=lambda: dict(TRAIT_LABELS))


DEFAULT_LABELS = SparkLabels()


def sparks_for(
    a_lists: HasLists,
    b_lists: HasLists,
    distance_km: float | None,
    labels: SparkLabels = DEFAULT_LABELS,
    nearby_km: float = DEFAULT_CONFIG.nearby_km,
) -> list[Spark]:
    """Up to 2 interests, 1 lifestyle, 1 trait, then «Viven cerca»; max 4; catalog order."""
    out: list[Spark] = []
    shared_i = set(a_lists.interests) & set(b_lists.interests)
    for iid in [i for i in labels.interests if i in shared_i][:2]:
        out.append(Spark(SparkKind.INTEREST, iid.value, labels.interests[iid]))
    shared_l = set(a_lists.lifestyle) & set(b_lists.lifestyle)
    for lid in [x for x in labels.lifestyle if x in shared_l][:1]:
        out.append(Spark(SparkKind.LIFESTYLE, lid.value, labels.lifestyle[lid]))
    shared_t = set(a_lists.traits) & set(b_lists.traits)
    for tid in [x for x in labels.traits if x in shared_t][:1]:
        out.append(Spark(SparkKind.TRAIT, tid.value, labels.traits[tid]))
    if distance_km is not None and distance_km <= nearby_km:
        out.append(Spark(SparkKind.NEARBY, None, NEARBY_LABEL))
    return out[:MAX_SPARKS]
