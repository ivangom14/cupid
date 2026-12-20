"""What makes the hub tell clients «query this conversation again» or revalidate sockets.

* `OutboxReader`: reads the connections outbox (`connection_events`: ids and kind only) every 2 s
  (or immediately when poked) and announces `conversation.changed` to the members of the match.
* `ChatSafetyListener`: registered in `app.state.safety.listeners`. Runs inside the safety
  transaction, so it only SCHEDULES (`after_commit`): the sockets of the affected accounts are
  revalidated and their counterparts told, never before the commit.
* `ChatSocketsLifecycle`: identity listener; remembers the conversations of a deleted account and,
  after the commit, tells the other members (the owner's sockets close through the revocation
  signal).
"""

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.infrastructure.models import ConversationModel
from cupid_api.modules.chat.realtime.hub import ChatHub
from cupid_api.modules.connections.application import chat_access
from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.safety.domain.policy import AccountSafety

logger = logging.getLogger("cupid_api.chat.realtime")

OUTBOX_BATCH = 500


def after_commit(session: AsyncSession, callback: Any) -> None:
    """Run `callback()` (sync, cheap: it schedules) once this transaction commits."""
    event.listen(session.sync_session, "after_commit", lambda _s: callback(), once=True)


class OutboxReader:
    def __init__(self, hub: ChatHub) -> None:
        self.hub = hub
        self.cursor: int | None = None
        self._lock = asyncio.Lock()

    async def ensure_started(self) -> None:
        """Called when a socket registers (and at start-up by the lifespan): from then on the
        events matter. Idempotent."""
        if self.cursor is None:
            await self.start_at_end()

    async def start_at_end(self) -> None:
        """Only events from now on matter: sockets that existed before the start are gone."""
        async with self.hub.sessions()() as session:
            self.cursor = await chat_access.latest_match_event_id(session)

    async def poll(self) -> int:
        """Announce every new outbox event; returns how many were read."""
        async with self._lock:
            if self.cursor is None:
                return 0  # never started: no socket has ever existed, nobody to tell
            assert self.cursor is not None  # noqa: S101
            total = 0
            while True:
                async with self.hub.sessions()() as session:
                    events = await chat_access.match_events_after(
                        session, self.cursor, OUTBOX_BATCH
                    )
                    if not events:
                        return total
                    if self.hub.total:
                        await self._announce(
                            session, list(dict.fromkeys(e.match_id for e in events if e.match_id))
                        )
                    # Only after announcing (D-06): a failure retries the same events next time
                    # (`conversation.changed` is idempotent).
                    self.cursor = events[-1].id
                    total += len(events)
                if len(events) < OUTBOX_BATCH:
                    return total

    async def _announce(self, session: AsyncSession, match_ids: list[uuid.UUID]) -> None:
        # One query for all, materialised or not (D-04): the match rows know the two members.
        members = await chat_access.members_of_matches(session, match_ids)
        for match_id in match_ids:
            pair = members.get(match_id)
            if pair is not None:
                await self.hub.announce_changed(match_id, pair)


class ChatSafetyListener:
    """`SafetyListener`: schedules work AFTER the commit of the safety transaction."""

    def __init__(self, hub: ChatHub, outbox: OutboxReader) -> None:
        self.hub = hub
        self.outbox = outbox

    async def on_block(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        # The block ended the match (outbox event `match_ended`): announce it right away.
        after_commit(session, lambda: self.hub.spawn(self._poke()))

    async def on_unblock(
        self, session: AsyncSession, blocker: uuid.UUID, blocked: uuid.UUID, now: datetime
    ) -> None:
        """Nothing is restored."""

    async def on_restriction_changed(
        self, session: AsyncSession, account_id: uuid.UUID, safety: AccountSafety, now: datetime
    ) -> None:
        after_commit(session, lambda: self.hub.spawn(self._restriction(account_id)))

    async def _poke(self) -> None:
        try:
            await self.outbox.poll()
        except Exception as exc:
            logger.error("chat outbox poll failed", extra={"error": type(exc).__name__})

    async def _restriction(self, account_id: uuid.UUID) -> None:
        if not self.hub.total:
            return  # nobody is connected: nothing to revalidate or announce (no queries at all)
        try:
            await self.hub.revalidate_accounts([account_id])
            async with self.hub.sessions()() as session:
                refs = await chat_access.active_match_refs(session, account_id)
            for ref in refs:
                await self.hub.announce_changed(ref.match_id, (ref.account_low, ref.account_high))
        except Exception as exc:
            logger.error("chat restriction notice failed", extra={"error": type(exc).__name__})


class ChatSocketsLifecycle:
    """Identity listener (registered BEFORE `ChatLifecycle`, which deletes the conversations)."""

    def __init__(self, hub: ChatHub) -> None:
        self.hub = hub
        self._counterparts: dict[uuid.UUID, list[tuple[uuid.UUID, uuid.UUID]]] = {}

    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        rows = (
            await session.execute(
                sa.select(
                    ConversationModel.match_id,
                    ConversationModel.account_low,
                    ConversationModel.account_high,
                ).where(
                    sa.or_(
                        ConversationModel.account_low == account_id,
                        ConversationModel.account_high == account_id,
                    )
                )
            )
        ).all()
        self._counterparts[account_id] = [
            (r.match_id, r.account_high if r.account_low == account_id else r.account_low)
            for r in rows
        ]

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        """Withdrawing consent ends matches: the outbox announces it."""

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        """Post-commit: the owner's sockets close through the revocation signal; tell the others
        their conversation is gone (they query it again and get «not available»)."""
        pending = self._counterparts.pop(account_id, [])
        try:
            self.hub.spawn(self._announce(account_id, pending))
        except Exception as exc:  # never fails the deletion
            logger.error("chat deletion notice failed", extra={"error": type(exc).__name__})
        return False

    async def _announce(
        self, account_id: uuid.UUID, pending: list[tuple[uuid.UUID, uuid.UUID]]
    ) -> None:
        await self.hub.revalidate_accounts([account_id])
        for conversation_id, other in pending:
            await self.hub.announce_changed(conversation_id, (other,))
