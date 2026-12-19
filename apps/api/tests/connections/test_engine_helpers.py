"""Helpers shared by the engine tests (7B): supported pairs built with REAL Cupid votes."""

import uuid
from datetime import date
from typing import Any

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.generation import (
    GenerationReport,
    generate_for_account,
    run_generation,
)
from cupid_api.modules.connections.domain.policy import RecommendationPolicy, with_overrides
from tests.evaluations.helpers import cupids, vote_new
from tests.matchmaking.helpers import Bed

__all__ = [
    "cctx",
    "generate",
    "lazy",
    "make_supported",
    "opportunities",
    "participants",
    "people",
    "policy",
    "supported_cupids",
]


def cctx(bed: Bed) -> ConnectionsContext:
    ctx: ConnectionsContext = bed.h.app.state.connections
    return ctx


def policy(bed: Bed, **changes: Any) -> RecommendationPolicy:
    """Swap the active policy for a modified copy (new version, as the policy rules demand)."""
    cctx(bed).policy = with_overrides(cctx(bed).policy, version="rec-test", **changes)
    return cctx(bed).policy


async def supported_cupids(bed: Bed, n: int = 5) -> list[uuid.UUID]:
    return await cupids(bed, n, prefix="SC")


async def people(bed: Bed, name: str, *, born_day: int = 1) -> tuple[uuid.UUID, uuid.UUID]:
    """A compatible woman and man (both seeking, indexed); no pair is generated."""
    bed.config(on_demand_seeds=0)
    woman = await bed.person(f"{name}W", born=date(1992, 3, born_day))
    man = await bed.person(
        f"{name}M", gender="man", genders=("woman",), born=date(1991, 5, born_day)
    )
    return woman, man


async def make_supported(
    bed: Bed,
    a: uuid.UUID,
    b: uuid.UUID,
    voters: list[uuid.UUID],
    decisions: tuple[str, ...] = ("fit", "fit", "fit", "fit", "fit"),
) -> uuid.UUID:
    """An active pair `a`-`b` whose current cycle becomes `supported` with REAL votes (sup-1:
    5 valid votes, 3 fits minimum). Pairs are supported one at a time, so each vote lands on it."""
    pair_id = await bed.make_pair(a, b)
    for voter, decision in zip(voters, decisions, strict=False):
        await vote_new(bed, voter, decision)
    state = await bed.scalar(
        "SELECT support_state FROM evaluation_pair_cycles WHERE pair_id = :p AND cycle = 1",
        p=pair_id,
    )
    assert state == "supported", state
    return pair_id


async def generate(bed: Bed, **kw: Any) -> GenerationReport:
    return await run_generation(bed.sm, cctx(bed), bed.now, **kw)


async def lazy(bed: Bed, account_id: uuid.UUID) -> int:
    async with bed.sm() as s:
        created = await generate_for_account(s, cctx(bed), account_id, bed.now)
        await s.commit()
    return created


async def opportunities(bed: Bed, **where: Any) -> list[Any]:
    clause = " AND ".join(f"{k} = :{k}" for k in where) or "true"
    return await bed.sql(
        f"SELECT * FROM connection_opportunities WHERE {clause} ORDER BY created_at, id", **where
    )


async def participants(bed: Bed, opportunity_id: uuid.UUID | None = None) -> list[Any]:
    if opportunity_id is None:
        return await bed.sql("SELECT * FROM connection_participants ORDER BY created_at, id")
    return await bed.sql(
        "SELECT * FROM connection_participants WHERE opportunity_id = :o ORDER BY account_id",
        o=opportunity_id,
    )
