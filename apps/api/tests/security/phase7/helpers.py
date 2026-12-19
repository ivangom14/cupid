"""Shared helpers of the Phase 7 security suite (fictitious people, real services)."""

import json
import uuid
from datetime import timedelta
from typing import Any

from tests.connections.factory import (
    Opp,
    api_pair,
    make_api_person,
    make_opp_between,
    matches,
    part_state,
)
from tests.matchmaking.helpers import ApiUser, Bed

__all__ = [
    "Opp",
    "Trio",
    "api_pair",
    "body",
    "couple",
    "decide",
    "delete_like_identity",
    "expire_now",
    "matches",
    "normalise",
    "op",
    "part_state",
    "problem",
    "stranger",
    "trio",
    "withdraw_consent",
]

# Everything the wire must never carry (names of fields) ...
FORBIDDEN_KEYS = {
    "gender",
    "email",
    "birthDate",
    "distance",
    "distanceKm",
    "fits",
    "noFits",
    "validCount",
    "supportFits",
    "supportValidCount",
    "supportState",
    "confidence",
    "accountId",
    "accountLow",
    "accountHigh",
    "otherAccountId",
    "otherDecision",
    "otherState",
    "otherViewedAt",
    "opportunityId",
    "endedBy",
    "pairId",
    "cupidAccountId",
    "cupidIds",
    "evaluationId",
    "photoId",
    "storageKey",
    "interestedCount",
    "viewers",
    "score",
    "rank",
    "closeReason",
    "invalidReason",
    "latitude",
    "longitude",
}


def body(
    decision: str = "interested", operation: uuid.UUID | None = None, **extra: Any
) -> dict[str, Any]:
    return {"decision": decision, "operationId": str(operation or uuid.uuid4()), **extra}


def op(operation: uuid.UUID | None = None) -> dict[str, str]:
    return {"operationId": str(operation or uuid.uuid4())}


def problem(r: Any) -> dict[str, Any]:
    """A problem+json body without the per-request fields."""
    data: dict[str, Any] = dict(r.json())
    for key in ("instance", "requestId", "traceId"):
        data.pop(key, None)
    return data


def normalise(doc: Any) -> Any:
    """A response without the per-request noise (signed URLs and their expiry, timestamps)."""
    text = json.dumps(doc, sort_keys=True)
    data = json.loads(text)

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: walk(v)
                for k, v in node.items()
                if k not in {"urls", "mediaExpiresAt", "recordedAt", "viewedAt", "deliveredAt"}
            }
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(data)


async def decide(user: ApiUser, rec: uuid.UUID | str, decision: str = "interested") -> Any:
    return await user.post(f"/recommendations/{rec}/decision", body(decision))


class Trio:
    """Ana and Ben (an open opportunity) plus Eve, a third person with no part in it."""

    def __init__(self, ana: ApiUser, ben: ApiUser, eve: ApiUser, opp: Opp) -> None:
        self.ana, self.ben, self.eve, self.opp = ana, ben, eve, opp

    @property
    def rec_ana(self) -> str:
        return str(self.opp.rec[self.ana.id])

    @property
    def rec_ben(self) -> str:
        return str(self.opp.rec[self.ben.id])


async def stranger(bed: Bed, email: str = "eve@example.com", name: str = "Eve") -> ApiUser:
    """A seeking, Cupid-enabled woman unrelated to the pair (a real HTTP identity)."""
    return await make_api_person(bed, email, name, gender="woman", genders=("man",), cupid=True)


async def trio(bed: Bed) -> Trio:
    ana, ben, opp = await api_pair(bed)
    return Trio(ana, ben, await stranger(bed), opp)


async def expire_now(bed: Bed, opp: Opp) -> None:
    """Make the opportunity's time run out WITHOUT moving the clock (tokens stay valid)."""
    await bed.sql(
        "UPDATE connection_opportunities SET available_at = :a, expires_at = :e WHERE id = :i",
        a=bed.now - timedelta(days=15),
        e=bed.now - timedelta(minutes=1),
        i=opp.id,
    )


async def delete_like_identity(bed: Bed, account_id: uuid.UUID) -> None:
    listeners = bed.h.app.state.identity.listeners
    async with bed.sm() as s:
        for listener in listeners:
            await listener.on_account_deleted(s, account_id, bed.now)
        await s.commit()
    async with bed.sm() as s:
        for listener in listeners:
            await listener.after_account_deleted(s, account_id)


async def withdraw_consent(bed: Bed, account_id: uuid.UUID) -> None:
    from cupid_api.modules.identity.domain.vocabulary import ConsentKind

    async with bed.sm() as s:
        for listener in bed.h.app.state.identity.listeners:
            await listener.on_consent_changed(
                s, account_id, ConsentKind.SENSITIVE_PROFILE_DATA, False, bed.now
            )
        await s.commit()


async def couple(bed: Bed, index: int, names: tuple[str, str]) -> tuple[ApiUser, ApiUser, Opp]:
    """A woman and a man (real HTTP identities) whose ages sit 7 years apart from every other
    couple's, with +-1 year windows, so several couples can live in one test without pairing up."""
    age = 24 + 7 * index
    born = f"{bed.now.year - age}-05-17"
    people = []
    for email, name, gender, genders in (
        (f"w{index}@example.com", names[0], "woman", ("man",)),
        (f"m{index}@example.com", names[1], "man", ("woman",)),
    ):
        user = await make_api_person(bed, email, name, gender=gender, genders=genders)
        await bed.sql("UPDATE accounts SET birth_date = :b WHERE id = :a", b=born, a=user.id)
        await bed.sql(
            "UPDATE search_preferences SET age_min = :lo, age_max = :hi WHERE account_id = :a",
            lo=age - 1,
            hi=age + 1,
            a=user.id,
        )
        await bed.refresh(user.id)
        people.append(user)
    opp = await make_opp_between(bed, people[0].id, people[1].id)
    return people[0], people[1], opp
