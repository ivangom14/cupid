"""Transaction-scoped advisory locks that serialise safety writes with the operations they gate.

Writers (block/unblock, apply/revoke restriction) take the EXCLUSIVE lock; gated operations (vote,
decision, match creation, assignment) take the SHARED lock BEFORE checking the policy. Either the
gated operation commits first, or it sees the new block/restriction: no window in between.

Lock order (ADR 0021 §7): safety advisory locks FIRST in a transaction, sorted by key, before any
row lock of any module.
"""

import uuid
from collections.abc import Iterable

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

_ACCOUNT_NS = "cupid.safety.account"
_PAIR_NS = "cupid.safety.pair"


def _account_key(account_id: uuid.UUID) -> str:
    return f"{_ACCOUNT_NS}:{account_id}"


def _pair_key(a: uuid.UUID, b: uuid.UUID) -> str:
    low, high = sorted((a, b))
    return f"{_PAIR_NS}:{low}:{high}"


async def _lock(session: AsyncSession, keys: Iterable[str], *, shared: bool) -> None:
    fn = "pg_advisory_xact_lock_shared" if shared else "pg_advisory_xact_lock"
    for key in sorted(set(keys)):
        await session.execute(sa.text(f"SELECT {fn}(hashtextextended(:k, 0))"), {"k": key})


async def lock_accounts(
    session: AsyncSession, ids: Iterable[uuid.UUID], *, shared: bool = True
) -> None:
    await _lock(session, (_account_key(i) for i in ids), shared=shared)


async def lock_pairs(
    session: AsyncSession, pairs: Iterable[tuple[uuid.UUID, uuid.UUID]], *, shared: bool = True
) -> None:
    await _lock(session, (_pair_key(a, b) for a, b in pairs), shared=shared)


async def lock_interaction(
    session: AsyncSession, a: uuid.UUID, b: uuid.UUID, *, shared: bool = True
) -> None:
    """Accounts + pair, in one sorted pass (what decisions/matches/votes need)."""
    await _lock(session, [_account_key(a), _account_key(b), _pair_key(a, b)], shared=shared)


async def lock_scope(
    session: AsyncSession,
    *,
    accounts: Iterable[uuid.UUID] = (),
    pairs: Iterable[tuple[uuid.UUID, uuid.UUID]] = (),
    shared: bool = True,
) -> None:
    """Any set of account and pair locks in ONE sorted pass (the only deadlock-free way to take
    several: a writer holds an exclusive set, so all must acquire in the same global order)."""
    keys = [_account_key(a) for a in accounts] + [_pair_key(a, b) for a, b in pairs]
    await _lock(session, keys, shared=shared)
