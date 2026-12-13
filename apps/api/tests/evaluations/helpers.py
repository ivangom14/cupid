"""Helpers of the evaluations tests: a tiny pool with ONE pair, many Cupids, direct voting."""

import uuid
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa

from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.application.record import Receipt, record_evaluation
from cupid_api.modules.evaluations.domain.model import Decision
from cupid_api.modules.matchmaking.application.assignment import OpenAssignment
from tests.matchmaking.helpers import Bed

PAIR_KEYS = {"pairId", "cycle", "fits", "noFits", "supportState", "confidence", "state"}


def ev_ctx(bed: Bed) -> EvaluationsContext:
    ctx: EvaluationsContext = bed.h.app.state.evaluations
    return ctx


async def one_pair(bed: Bed) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """A woman and a man who are compatible, with their (single) active pair: (w, m, pair_id)."""
    bed.config(on_demand_seeds=0)
    woman = await bed.person("Ana", born=date(1992, 3, 10))
    man = await bed.person("Ben", gender="man", genders=("woman",), born=date(1991, 5, 2))
    await bed.generate()
    row = await bed.pair_status(woman, man)
    assert row is not None and row.status == "active"
    return woman, man, row.id


async def cupid(bed: Bed, name: str) -> uuid.UUID:
    return await bed.person(name, seeking=False, index=False, genders=())


async def cupids(bed: Bed, n: int, prefix: str = "C") -> list[uuid.UUID]:
    return [await cupid(bed, f"{prefix}{i}") for i in range(n)]


async def assigned(bed: Bed, who: uuid.UUID) -> OpenAssignment:
    """The pair assigned to `who` (must exist)."""
    result = await bed.assign(who, 1)
    assert result.items, "nothing assigned"
    return result.items[0]


async def vote(
    bed: Bed,
    who: uuid.UUID,
    assignment_id: uuid.UUID,
    decision: str = "fit",
    op: uuid.UUID | None = None,
    *,
    now: datetime | None = None,
) -> Receipt:
    async with bed.sm() as s:
        return await record_evaluation(
            s,
            ev_ctx(bed),
            who,
            assignment_id,
            Decision(decision),
            op or uuid.uuid4(),
            now or bed.now,
        )


async def vote_new(bed: Bed, who: uuid.UUID, decision: str = "fit") -> Receipt:
    """Assign the pair to `who` and vote on it."""
    item = await assigned(bed, who)
    return await vote(bed, who, item.assignment.id, decision)


async def cycle_row(bed: Bed, pair_id: uuid.UUID, cycle: int = 1) -> Any:
    rows = await bed.sql(
        "SELECT * FROM evaluation_pair_cycles WHERE pair_id = :p AND cycle = :c", p=pair_id, c=cycle
    )
    return rows[0] if rows else None


async def votes(bed: Bed, **where: Any) -> list[Any]:
    clause = " AND ".join(f"{k} = :{k}" for k in where) or "true"
    return await bed.sql(
        f"SELECT * FROM evaluations WHERE {clause} ORDER BY created_at, id", **where
    )


async def count(bed: Bed, table: str) -> int:
    return int(await bed.scalar(f"SELECT count(*) FROM {sa.text(table).text}"))
