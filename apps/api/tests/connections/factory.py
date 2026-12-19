"""Fixtures of the connection tests (Phase 7C): real people, real pairs, REAL votes up to `supported`.

`open_opportunity` inserts the opportunity, its two participations, the attribution evidence and the
pair lock exactly as `generation._generate_one` does (ADR 0019 §3, §7). It is a TEST FIXTURE: the
production path is generation; the decision/match/lifecycle code under test is the real one.
Everything fictitious (`@example.com`).
"""

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.events import EventKind, emit
from cupid_api.modules.connections.domain.rules import expires_at
from cupid_api.modules.connections.infrastructure.models import (
    EvidenceModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.evaluations.application.support_queries import contributing_evaluations
from cupid_api.modules.matchmaking.application import connection_hooks as hooks
from tests.evaluations.helpers import cupids, cycle_row, vote
from tests.matchmaking.helpers import MADRID, ApiUser, Bed


def conn_ctx(bed: Bed) -> ConnectionsContext:
    ctx: ConnectionsContext = bed.h.app.state.connections
    return ctx


@dataclass
class Opp:
    """An open shared opportunity: who, which pair and each person's recommendation id."""

    id: uuid.UUID
    pair_id: uuid.UUID
    low: uuid.UUID
    high: uuid.UUID
    rec: dict[uuid.UUID, uuid.UUID]  # account -> participant id (their public handle)
    cupids: list[uuid.UUID] = field(default_factory=list)
    people: tuple[uuid.UUID, uuid.UUID] = field(default=(uuid.UUID(int=0), uuid.UUID(int=0)))

    def other(self, account_id: uuid.UUID) -> uuid.UUID:
        return self.high if account_id == self.low else self.low


COUPLE_STEP = 6  # years between couples: narrow age windows keep couples from pairing up


async def backed_pair(
    bed: Bed, woman: uuid.UUID | None = None, man: uuid.UUID | None = None, votes: int = 5
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, list[uuid.UUID]]:
    """A compatible pair whose cycle reached `supported` through real votes of `votes` Cupids.

    Without people given, a new couple is created whose ages are 6 years apart from every other
    couple's, with preferences of ±1 year, so several backed pairs can live in one test without
    becoming each other's candidates."""
    index = bed.counter
    bed.counter += 1
    if woman is None or man is None:
        age = 22 + COUPLE_STEP * index
        woman = await bed.person(
            f"Ana{index}", born=date(bed.now.year - age, 3, 1), age=(age, age + 2)
        )
        man = await bed.person(
            f"Ben{index}",
            gender="man",
            genders=("woman",),
            born=date(bed.now.year - age - 1, 3, 1),
            age=(age - 1, age + 1),
        )
    bed.config(on_demand_seeds=0)
    await bed.generate()
    row = await bed.pair_status(woman, man)
    assert row is not None and row.status == "active"
    pair_id = row.id
    voters = await cupids(bed, votes, prefix=f"V{index}-")
    for voter in voters:
        got = await bed.assign(voter, 10)
        item = next(i for i in got.items if i.pair.id == pair_id)
        await vote(bed, voter, item.assignment.id, "fit")
    cycle = await cycle_row(bed, pair_id)
    assert cycle.support_state == "supported", cycle.support_state
    return woman, man, pair_id, voters


async def open_opportunity(
    bed: Bed,
    pair_id: uuid.UUID,
    *,
    ttl_days: int | None = None,
    now: datetime | None = None,
) -> Opp:
    """Create the shared opportunity of a supported pair (a fixture equal to generation)."""
    ctx = conn_ctx(bed)
    moment = now or bed.now
    pair = (await bed.sql("SELECT * FROM matchmaking_pairs WHERE id = :p", p=pair_id))[0]
    cycle = await cycle_row(bed, pair_id, pair.evaluation_cycle)
    opp_id = uuid.uuid4()
    rec = {pair.account_low: uuid.uuid4(), pair.account_high: uuid.uuid4()}
    async with bed.sm() as s:
        votes = await contributing_evaluations(s, pair_id, pair.evaluation_cycle)
        s.add(
            OpportunityModel(
                id=opp_id,
                pair_id=pair_id,
                account_low=pair.account_low,
                account_high=pair.account_high,
                cycle=pair.evaluation_cycle,
                rules_version=ctx.policy.version,
                attribution_version=ctx.policy.attribution_version,
                support_policy_version=cycle.policy_version,
                support_valid_count=cycle.valid_count,
                support_fits=cycle.fits,
                supported_at=cycle.supported_at,
                created_at=moment,
                available_at=moment,
                expires_at=moment + timedelta(days=ttl_days)
                if ttl_days
                else expires_at(moment, ctx.policy),
            )
        )
        await s.flush()
        for account, other in (
            (pair.account_low, pair.account_high),
            (pair.account_high, pair.account_low),
        ):
            s.add(
                ParticipantModel(
                    id=rec[account],
                    opportunity_id=opp_id,
                    account_id=account,
                    other_account_id=other,
                    delivered_at=moment,
                    created_at=moment,
                    updated_at=moment,
                )
            )
        for v in votes:
            assert v.cupid_account_id is not None
            s.add(
                EvidenceModel(
                    opportunity_id=opp_id,
                    evaluation_id=v.evaluation_id,
                    cupid_account_id=v.cupid_account_id,
                    decision=v.decision,
                    recorded_at=moment,
                )
            )
        await hooks.set_recommendation_lock(s, {pair_id: "recommended"})
        emit(s, EventKind.RECOMMENDATION_CREATED, moment, opportunity_id=opp_id)
        await s.commit()
    return Opp(
        id=opp_id,
        pair_id=pair_id,
        low=pair.account_low,
        high=pair.account_high,
        rec=rec,
        cupids=[v.cupid_account_id for v in votes if v.cupid_account_id],
        people=(pair.account_low, pair.account_high),
    )


async def make_opp(bed: Bed, **kwargs: Any) -> Opp:
    """A fresh backed pair + its open opportunity (Ana/Ben + five Cupids)."""
    _w, _m, pair_id, _voters = await backed_pair(bed)
    return await open_opportunity(bed, pair_id, **kwargs)


async def make_opp_between(bed: Bed, woman: uuid.UUID, man: uuid.UUID, **kwargs: Any) -> Opp:
    _w, _m, pair_id, _voters = await backed_pair(bed, woman, man)
    return await open_opportunity(bed, pair_id, **kwargs)


# ------------------------------------------------------------------------------ database peeks
async def part_state(bed: Bed, rec_id: uuid.UUID) -> Any:
    rows = await bed.sql("SELECT * FROM connection_participants WHERE id = :i", i=rec_id)
    return rows[0] if rows else None


async def opp_row(bed: Bed, opp_id: uuid.UUID) -> Any:
    rows = await bed.sql("SELECT * FROM connection_opportunities WHERE id = :i", i=opp_id)
    return rows[0] if rows else None


async def matches(bed: Bed) -> list[Any]:
    return await bed.sql("SELECT * FROM matches ORDER BY created_at, id")


async def events(bed: Bed, kind: str | None = None) -> list[Any]:
    where = "WHERE kind = :k" if kind else ""
    return await bed.sql(
        f"SELECT * FROM connection_events {where} ORDER BY id", **({"k": kind} if kind else {})
    )


async def pair_lock(bed: Bed, pair_id: uuid.UUID) -> str | None:
    lock = await bed.scalar(
        "SELECT recommendation_lock FROM matchmaking_pairs WHERE id = :p", p=pair_id
    )
    return None if lock is None else str(lock)


async def operations_of(bed: Bed, account_id: uuid.UUID) -> list[Any]:
    return await bed.sql(
        "SELECT * FROM connection_operations WHERE account_id = :a ORDER BY created_at",
        a=account_id,
    )


# ------------------------------------------------------------------------------ HTTP people
async def make_api_person(
    bed: Bed,
    email: str,
    name: str,
    *,
    gender: str,
    genders: tuple[str, ...],
    cupid: bool = False,
    seeking: bool = True,
) -> ApiUser:
    """A real signed-in API user whose profile is then completed by SQL so the engine, the live
    revalidation and the photo serving all accept them (born 1990-05-17, Madrid, one photo)."""
    user = await bed.api_user(email, name)
    consent = await bed.scalar(
        "SELECT count(*) FROM consent_records WHERE account_id = :a AND kind = 'sensitive_profile_data'",
        a=user.id,
    )
    if not consent:
        from tests.matchmaking.helpers import CONSENT_VERSION

        await bed.sql(
            "INSERT INTO consent_records (account_id, kind, version, status)"
            " VALUES (:a, 'sensitive_profile_data', :v, 'accepted')",
            a=user.id,
            v=CONSENT_VERSION,
        )
    await bed.sql(
        "UPDATE profiles SET locality_id = :c, gender = :g, bio = 'Me gusta caminar.',"
        " occupation = 'Docente', is_cupid = :cupid, is_seeking = :seeking WHERE account_id = :a",
        c=MADRID,
        g=gender,
        cupid=cupid or not seeking,
        seeking=seeking,
        a=user.id,
    )
    for position, interest in enumerate(("running", "books")):
        await bed.sql(
            "INSERT INTO profile_interests (account_id, interest_id, position) VALUES (:a, :i, :p)",
            a=user.id,
            i=interest,
            p=position,
        )
    await bed.sql(
        "INSERT INTO search_preferences (account_id, genders, any_gender, age_min, age_max,"
        " max_distance_km) VALUES (:a, :g, false, 25, 45, 50)",
        a=user.id,
        g=list(genders),
    )
    await bed.sql(
        "INSERT INTO profile_photos (id, account_id, client_upload_id, status, position,"
        " storage_key, width, height, byte_size, ready_at) VALUES (gen_random_uuid(), :a,"
        " gen_random_uuid(), 'ready', 0, :k, 800, 1000, 100, now())",
        a=user.id,
        k=uuid.uuid4().hex,
    )
    if seeking:
        await bed.refresh(user.id)
    return user


async def api_pair(bed: Bed) -> tuple[ApiUser, ApiUser, Opp]:
    """Two API users (Ana, Ben) with an open opportunity: the HTTP tests' workhorse."""
    ana = await make_api_person(bed, "ana@example.com", "Ana", gender="woman", genders=("man",))
    ben = await make_api_person(bed, "ben@example.com", "Ben", gender="man", genders=("woman",))
    opp = await make_opp_between(bed, ana.id, ben.id)
    return ana, ben, opp


# ------------------------------------------------------------------------------ use-case drivers
async def decide_as(
    bed: Bed,
    opp: Opp,
    who: uuid.UUID,
    decision: str = "interested",
    op: uuid.UUID | None = None,
    *,
    now: datetime | None = None,
) -> Any:
    from cupid_api.modules.connections.application import decisions
    from cupid_api.modules.connections.domain.rules import Decision

    async with bed.sm() as s:
        return await decisions.decide(
            s,
            conn_ctx(bed),
            who,
            opp.rec[who],
            Decision(decision),
            op or uuid.uuid4(),
            now or bed.now,
        )


async def revert_as(
    bed: Bed,
    opp: Opp,
    who: uuid.UUID,
    kind: str,
    op: uuid.UUID | None = None,
    *,
    now: datetime | None = None,
) -> Any:
    from cupid_api.modules.connections.application import decisions
    from cupid_api.modules.connections.domain.rules import RevertKind

    async with bed.sm() as s:
        return await decisions.revert(
            s,
            conn_ctx(bed),
            who,
            opp.rec[who],
            RevertKind(kind),
            op or uuid.uuid4(),
            now or bed.now,
        )


async def matched_opp(bed: Bed) -> tuple[Opp, uuid.UUID]:
    """An opportunity both people accepted: (opportunity, match id)."""
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low)
    receipt = await decide_as(bed, opp, opp.high)
    assert receipt.match_id is not None
    return opp, receipt.match_id
