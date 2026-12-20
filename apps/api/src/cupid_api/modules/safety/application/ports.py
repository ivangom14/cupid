"""Interfaces other modules implement and register at start-up (ADR 0021 §4). Safety never imports
matchmaking, evaluations, connections or moderation: they plug in here (no circular imports).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.safety.domain.policy import AccountSafety
from cupid_api.modules.safety.domain.vocabulary import BlockSource, TargetKind

# A finished interaction (assignment completed/expired, recommendation closed, match ended) can
# still be blocked or reported for this long by the person who legitimately took part in it.
RECENT_INTERACTION_WINDOW = timedelta(days=30)

Side = Literal["a", "b"]


@dataclass(frozen=True)
class TargetRef:
    """What the client sends: a handle it legitimately holds, never another account id.

    - `assignment_member`: `id` = assignment id, `side` = 'a' | 'b' (the person in the pair);
    - `recommendation`: `id` = my recommendation (participation) id;
    - `match`: `id` = my match id;
    - `photo` / `profile`: `via` = one of the three above (+ `side` for assignments),
      `position` = photo position 0..5 (photo only). Resolved by moderation.
    - `message` / `conversation`: resolved by `chat` (Phase 9): a message I got / my chat.
    """

    kind: TargetKind
    id: uuid.UUID
    side: Side | None = None
    via: TargetKind | None = None
    position: int | None = None


@dataclass(frozen=True)
class ResolvedTarget:
    """The person behind a handle, as seen by `actor`. Internal: never returned to clients."""

    account_id: uuid.UUID
    kind: TargetKind  # the interaction kind actually resolved (never photo/profile)
    interaction_id: uuid.UUID  # assignment / participation / match id
    live: bool  # True: currently authorised; False: within RECENT_INTERACTION_WINDOW
    source: BlockSource


class TargetResolver(Protocol):
    """Implemented by matchmaking (assignment_member) and connections (recommendation, match).

    `resolve` returns None when the handle is unknown, not the actor's, or older than the recent
    window: callers answer the same 404 in every case (no enumeration)."""

    kinds: frozenset[TargetKind]

    async def resolve(
        self, session: AsyncSession, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> ResolvedTarget | None: ...

    async def release(
        self, session: AsyncSession, actor_id: uuid.UUID, ref: TargetRef, now: datetime
    ) -> None:
        """Safety exit: leave the interaction WITHOUT any vote/decision (e.g. a Cupido closes the
        assignment as `safety_exit`). Idempotent; no-op for kinds where it makes no sense."""


class SafetyListener(Protocol):
    """Effects of blocks and restrictions on other modules. Run INSIDE the safety transaction,
    after safety's advisory locks; must not commit; must be idempotent; touch only the affected
    resources (never recompute everything)."""

    async def on_block(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None: ...

    async def on_unblock(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        """Must NOT restore anything (matches, acceptances, pairs). Usually a no-op."""

    async def on_restriction_changed(
        self, session: AsyncSession, account_id: uuid.UUID, safety: AccountSafety, now: datetime
    ) -> None:
        """Called when the account's effective safety state may have changed (applied, revoked,
        expired). `safety` is the state AFTER the change."""
