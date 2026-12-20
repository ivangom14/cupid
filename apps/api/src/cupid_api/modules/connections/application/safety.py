"""Central safety authorisation of connections (ADR 0020 §6, ADR 0021).

Every path that creates, delivers or opens a recommendation or a match asks here. The answer is
the ONE central policy of the `safety` module (`authorize_pairs`): both accounts ACTIVE, no block
either way (lifted blocks still count during their cool-down for proposals), and the capabilities
of the interaction context (`discover` to be recommended, `contact` to decide or match).

`connect_verdicts` classifies WHY a pair is refused, because the consequences differ:

* `BLOCKED`   permanent: the opportunity is closed (invalidated) and can never be recovered;
* `INACTIVE`  transient: a disabled account may come back (Finding D-01);
* `RESTRICTED` transient: a measure may be lifted or expire; the opportunity is PAUSED (neither
  delivered nor decidable) exactly like an inactive account, and matches show `restricted`.

No cache: every call reads PostgreSQL in the caller's transaction. A safety refusal is never
reversible through a recommendation recovery.
"""

import uuid
from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import account_facts_many
from cupid_api.modules.safety.application.policy import (
    authorize_pairs,
    blocked_pairs,
    safety_of_many,
)
from cupid_api.modules.safety.domain.policy import pair_allowed
from cupid_api.modules.safety.domain.vocabulary import InteractionContext

Pair = tuple[uuid.UUID, uuid.UUID]

DEFAULT_CONTEXT = InteractionContext.RECOMMENDATION


class ConnectVerdict(StrEnum):
    OK = "ok"
    BLOCKED = "blocked"
    INACTIVE = "inactive"
    RESTRICTED = "restricted"


def _now(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


async def active_accounts(session: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    facts = await account_facts_many(session, sorted(set(ids)))
    return {account_id for account_id, f in facts.items() if f.active}


async def can_connect_many(
    session: AsyncSession,
    pairs: Collection[Pair],
    now: datetime | None = None,
    context: InteractionContext = DEFAULT_CONTEXT,
) -> dict[Pair, bool]:
    """Verdict per `(a, b)` people pair in `context` (fixed number of queries, no N+1)."""
    wanted = list(dict.fromkeys(pairs))
    return await authorize_pairs(session, wanted, context, _now(now))


async def can_connect(
    session: AsyncSession,
    a: uuid.UUID,
    b: uuid.UUID,
    now: datetime | None = None,
    context: InteractionContext = DEFAULT_CONTEXT,
) -> bool:
    return (await can_connect_many(session, [(a, b)], now, context))[(a, b)]


async def connect_verdicts(
    session: AsyncSession,
    pairs: Collection[Pair],
    now: datetime | None = None,
    contexts: Sequence[InteractionContext] = (DEFAULT_CONTEXT,),
) -> dict[Pair, ConnectVerdict]:
    """Why each pair is (not) allowed in EVERY given context (the strictest answer wins).
    A fixed number of queries: facts, restrictions and blocks are read once for all contexts."""
    moment = _now(now)
    wanted = list(dict.fromkeys(pairs))
    if not wanted:
        return {}
    ids = {m for p in wanted for m in p}
    facts = await account_facts_many(session, sorted(ids))
    states = await safety_of_many(session, ids, moment)
    blocked = {
        context: await blocked_pairs(session, wanted, moment, context=context)
        for context in contexts
    }
    out: dict[Pair, ConnectVerdict] = {}
    for a, b in wanted:
        fa, fb = facts.get(a), facts.get(b)
        key = frozenset((a, b))
        if any(key in blocked[c] for c in contexts):
            out[(a, b)] = ConnectVerdict.BLOCKED
        elif a == b or fa is None or fb is None or not (fa.active and fb.active):
            out[(a, b)] = ConnectVerdict.INACTIVE
        elif all(pair_allowed(c, states[a], states[b], blocked=False) for c in contexts):
            out[(a, b)] = ConnectVerdict.OK
        else:
            out[(a, b)] = ConnectVerdict.RESTRICTED
    return out
