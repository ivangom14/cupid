"""Central safety authorisation of connections (ADR 0020 §6; prepared for Phase 8).

Every path that creates, delivers or opens a recommendation or a match asks `can_connect`. Today
it only requires both accounts to be ACTIVE (disabled/deleted ⇒ no). Phase 8 adds here: blocks
between users, reports under review, suspensions, contact restrictions and profile/photo
moderation. A safety refusal is never reversible through a recommendation recovery.
"""

import uuid
from collections.abc import Collection

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import account_facts_many


async def active_accounts(session: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    facts = await account_facts_many(session, sorted(set(ids)))
    return {account_id for account_id, f in facts.items() if f.active}


async def can_connect_many(
    session: AsyncSession, pairs: Collection[tuple[uuid.UUID, uuid.UUID]]
) -> dict[tuple[uuid.UUID, uuid.UUID], bool]:
    """Verdict per `(a, b)` people pair, in one query (no N+1)."""
    wanted = list(dict.fromkeys(pairs))
    active = await active_accounts(session, {m for p in wanted for m in p})
    return {(a, b): a in active and b in active and a != b for a, b in wanted}


async def can_connect(session: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> bool:
    return (await can_connect_many(session, [(a, b)]))[(a, b)]
