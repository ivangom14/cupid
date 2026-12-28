"""«Chispas en común» of connections: only real declared coincidences of both people."""

from collections.abc import Collection
from typing import Protocol

from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG
from cupid_api.modules.matchmaking.domain.model import Spark, SparkKind
from cupid_api.modules.profiles.domain.catalog import INTEREST_LABELS, INTERESTS, InterestId

MAX_INTEREST_SPARKS = 3
NEARBY_LABEL = "Viven cerca"


class HasInterests(Protocol):
    """Anything with the declared interests (CandidateFacts, a public profile view, ...)."""

    @property
    def interests(self) -> Collection[InterestId]: ...


def sparks_for(
    a_person: HasInterests,
    b_person: HasInterests,
    distance_km: float | None,
    nearby_km: float = DEFAULT_CONFIG.nearby_km,
) -> list[Spark]:
    """Up to 3 shared interests (catalog order), then «Viven cerca»."""
    shared = set(a_person.interests) & set(b_person.interests)
    out = [
        Spark(SparkKind.INTEREST, i.value, INTEREST_LABELS[i]) for i in INTERESTS if i in shared
    ][:MAX_INTEREST_SPARKS]
    if distance_km is not None and distance_km <= nearby_km:
        out.append(Spark(SparkKind.NEARBY, None, NEARBY_LABEL))
    return out
