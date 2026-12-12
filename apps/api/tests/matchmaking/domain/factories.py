from datetime import date
from uuid import UUID, uuid4

from cupid_api.modules.matchmaking.domain.model import CandidateFacts
from cupid_api.modules.profiles.domain.catalog import Gender, InterestId, LifestyleId, TraitId

TODAY = date(2026, 12, 11)


def make(
    *,
    gender: Gender = Gender.WOMAN,
    born: date = date(1997, 3, 1),
    accepts: tuple[Gender, ...] = (Gender.MAN,),
    any_gender: bool = False,
    age: tuple[int, int] = (18, 99),
    km: int = 50,
    locality: str = "28079",
    interests: frozenset[InterestId] = frozenset(),
    lifestyle: frozenset[LifestyleId] = frozenset(),
    traits: frozenset[TraitId] = frozenset(),
    account_id: UUID | None = None,
) -> CandidateFacts:
    return CandidateFacts(
        account_id=account_id or uuid4(),
        gender=gender,
        birth_date=born,
        any_gender=any_gender,
        accepted_genders=frozenset() if any_gender else frozenset(accepts),
        age_min=age[0],
        age_max=age[1],
        max_distance_km=km,
        locality_id=locality,
        interests=interests,
        lifestyle=lifestyle,
        traits=traits,
    )
