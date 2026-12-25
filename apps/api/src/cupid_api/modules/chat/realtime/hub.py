"""In-memory hub of the chat sockets (contract 09 §5, ADR 0024 §5). ONE API instance.

The hub only ANNOUNCES what PostgreSQL already holds: nothing is stored here and a lost frame is
recovered by the client with `GET .../messages?after=<seq>`. It never logs frame contents.

* registry per account and per session; at most `sockets_per_account` per account (the oldest
  is closed with 4409) and a global ceiling
  (unauthenticated sockets included);
* `ChatNotifier`: `message.created` / `conversation.read` to every socket of the members, after
  checking in ONE query that the destination sessions are still valid (revoked, expired or
  inactive ⇒ closed with 4401 and nothing delivered);
* revalidation (`revalidate_accounts`, `sweep`): session, account status, requirements,
  suspension and `contact`, called by the periodic sweep and by after-commit triggers;
* `conversation.changed` (`announce_changed`), driven by the connections outbox, safety measures
  and account deletion.
"""

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import Coroutine, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fastapi import FastAPI, WebSocket
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.chat.application.views import ConversationRef, MessageView
from cupid_api.modules.chat.presentation.mapping import to_message
from cupid_api.modules.chat.realtime import frames as f
from cupid_api.modules.chat.realtime.frames import Close
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.service import IdentityService
from cupid_api.modules.identity.application.sessions import live_session_ids
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.domain.vocabulary import Capability

logger = logging.getLogger("cupid_api.chat.realtime")

SEND_TIMEOUT_SECONDS = 5.0
DEFAULT_MAX_CONNECTIONS = 2000


@dataclass(eq=False)
class Connection:
    """One authenticated socket. `token` is kept in memory only, to re-run the authentication on
    every operation and sweep (so a revoked or expired session is noticed at once)."""

    ws: WebSocket
    account_id: uuid.UUID
    session_id: uuid.UUID
    token: str
    token_expires_at: datetime
    ip: str
    opened_at: float = field(default_factory=time.monotonic)
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    closing: bool = False
    invalid_frames: int = 0


@dataclass(frozen=True, slots=True)
class Admitted:
    account_id: uuid.UUID
    session_id: uuid.UUID
    token_expires_at: datetime


class ChatHub:
    """Implements `ChatNotifier`; attach with `chat.bootstrap.attach_notifier`."""

    def __init__(self, app: FastAPI, *, max_connections: int = DEFAULT_MAX_CONNECTIONS) -> None:
        self.app = app
        self.max_connections = max_connections
        self._by_account: dict[uuid.UUID, list[Connection]] = {}
        # Accepted sockets that have not authenticated yet; they count toward the ceiling (B-07).
        self.pending: set[WebSocket] = set()
        self._tasks: set[asyncio.Task[Any]] = set()

    # ------------------------------------------------------------------ collaborators
    @property
    def ctx(self) -> ChatContext:
        ctx: ChatContext = self.app.state.chat
        return ctx

    @property
    def identity(self) -> IdentityContainer:
        container: IdentityContainer = self.app.state.identity
        return container

    def sessions(self) -> async_sessionmaker[AsyncSession]:
        maker: async_sessionmaker[AsyncSession] = self.app.state.sessionmaker
        return maker

    def now(self) -> datetime:
        return self.identity.clock.now()

    # ------------------------------------------------------------------ registry
    @property
    def total(self) -> int:
        return sum(len(v) for v in self._by_account.values())

    @property
    def full(self) -> bool:
        return self.total + len(self.pending) >= self.max_connections

    def connections_of(self, account_ids: Iterable[uuid.UUID]) -> list[Connection]:
        out: list[Connection] = []
        for account_id in dict.fromkeys(account_ids):
            out.extend(c for c in self._by_account.get(account_id, ()) if not c.closing)
        return out

    def all_connections(self) -> list[Connection]:
        return [c for conns in self._by_account.values() for c in conns if not c.closing]

    async def register(self, conn: Connection) -> None:
        """Admit the socket; if the account already has the maximum, the OLDEST is replaced."""
        conns = self._by_account.setdefault(conn.account_id, [])
        conns.append(conn)
        limit = self.ctx.policy.sockets_per_account
        while len([c for c in conns if not c.closing]) > limit:
            oldest = min((c for c in conns if not c.closing), key=lambda c: c.opened_at)
            await self.close(oldest, Close.REPLACED, "replaced")

    def unregister(self, conn: Connection) -> None:
        conns = self._by_account.get(conn.account_id)
        if conns is None:
            return
        with contextlib.suppress(ValueError):
            conns.remove(conn)
        if not conns:
            self._by_account.pop(conn.account_id, None)

    def spawn(self, coro: Coroutine[Any, Any, Any]) -> None:
        """Run a notification task in the background (strong reference until done)."""
        try:
            task = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:  # no loop: nobody to notify
            coro.close()
            return
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def close(self, conn: Connection, code: int, reason: str = "") -> None:
        """Idempotent: closes the socket with an application code (no sensitive reason text)."""
        if conn.closing:
            return
        conn.closing = True
        self.unregister(conn)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(conn.ws.close(code=int(code), reason=reason), 2.0)

    async def shutdown(self) -> None:
        for conn in self.all_connections():
            await self.close(conn, Close.GOING_AWAY, "shutdown")
        for task in list(self._tasks):
            task.cancel()
        for task in list(self._tasks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    # ------------------------------------------------------------------ authorisation
    async def admit(self, token: str) -> Admitted | Close:
        """Authenticate a token and check what the socket needs: live session, active account,
        no pending requirements (4403), not suspended and `contact` allowed (4403). A bad or
        expired token or a revoked session ⇒ 4401."""
        now = self.now()
        try:
            async with self.sessions()() as session:
                service = IdentityService(session, self.identity)
                auth = await service.authenticate(token)
                account_id, session_id = auth.account.id, auth.session.id
                if (await service.snapshot(auth.account)).requirements:
                    return Close.FORBIDDEN
                state = await safety_of(session, account_id, now)
                if state.suspended or not state.allows(Capability.CONTACT):
                    return Close.FORBIDDEN
            expires = self.identity.tokens.verify(token, now).expires_at
        except AuthError:
            return Close.UNAUTHENTICATED
        return Admitted(account_id, session_id, expires)

    async def recheck(self, conn: Connection) -> Close | None:
        """Re-run the admission of an open socket. None = still fine (or undecidable right now:
        a database hiccup never kicks anybody out)."""
        try:
            verdict = await self.admit(conn.token)
        except Exception as exc:
            logger.error("chat recheck failed", extra={"error": type(exc).__name__})
            return None
        if isinstance(verdict, Close):
            return verdict
        if verdict.account_id != conn.account_id or verdict.session_id != conn.session_id:
            return Close.UNAUTHENTICATED  # pragma: no cover - a token never changes identity
        return None

    async def revalidate(self, conns: Iterable[Connection]) -> int:
        """Recheck sockets and close those no longer allowed; returns how many were closed."""
        closed = 0
        gate = asyncio.Semaphore(8)

        async def one(conn: Connection) -> None:
            nonlocal closed
            async with gate:
                if conn.closing:
                    return
                verdict = await self.recheck(conn)
                if verdict is not None:
                    closed += 1
                    await self.close(conn, verdict, "revalidated")

        await asyncio.gather(*(one(c) for c in list(conns)))
        return closed

    async def revalidate_accounts(self, account_ids: Iterable[uuid.UUID]) -> int:
        return await self.revalidate(self.connections_of(account_ids))

    async def sweep(self) -> int:
        """The periodic revalidation of EVERY socket."""
        return await self.revalidate(self.all_connections())

    def on_sessions_revoked(self, account_id: uuid.UUID) -> None:
        """Identity signal (after commit): logout, revoked session, password change, suspension,
        deletion... Cheap when the account has no sockets."""
        if account_id in self._by_account:
            self.spawn(self.revalidate_accounts([account_id]))

    async def _live(self, conns: list[Connection]) -> list[Connection]:
        """Keep only sockets whose session is valid NOW (one query); close the others with 4401
        BEFORE anything is delivered to them."""
        if not conns:
            return []
        now = self.now()
        try:
            async with self.sessions()() as session:
                alive = await live_session_ids(session, {c.session_id for c in conns}, now)
        except Exception as exc:
            logger.error("chat session check failed", extra={"error": type(exc).__name__})
            return []  # fail closed: the client recovers over HTTP
        out: list[Connection] = []
        for conn in conns:
            if conn.session_id in alive and conn.token_expires_at > now:
                out.append(conn)
            else:
                await self.close(conn, Close.UNAUTHENTICATED, "session ended")
        return out

    # ------------------------------------------------------------------ sending
    async def send(self, conn: Connection, frame: f.ServerFrame) -> bool:
        if conn.closing:
            return False
        data = f.encode(frame)
        try:
            async with conn.send_lock:
                await asyncio.wait_for(conn.ws.send_text(data), SEND_TIMEOUT_SECONDS)
        except Exception:
            # Slow or broken peer: drop it (it will reconnect and recover over HTTP).
            self.spawn(self.close(conn, Close.GOING_AWAY, "send failed"))
            return False
        return True

    async def _fan_out(
        self, members: Iterable[uuid.UUID], build: Any
    ) -> None:  # build(conn) -> frame | None
        conns = await self._live(self.connections_of(members))
        frames = [(c, build(c)) for c in conns]
        await asyncio.gather(*(self.send(c, fr) for c, fr in frames if fr is not None))

    # ------------------------------------------------------------------ ChatNotifier
    async def message_created(self, ref: ConversationRef, message: MessageView) -> None:
        await self._fan_out(
            ref.member_ids(),
            lambda c: f.ChatMessageCreatedFrame(
                conversation_id=ref.id, message=to_message(message, ref, c.account_id)
            ),
        )

    async def read_updated(
        self, ref: ConversationRef, reader_id: uuid.UUID, up_to_seq: int, reader_unread: int
    ) -> None:
        def build(conn: Connection) -> f.ChatConversationReadFrame:
            mine = conn.account_id == reader_id
            return f.ChatConversationReadFrame(
                conversation_id=ref.id,
                reader="me" if mine else "other",
                up_to_seq=up_to_seq,
                unread_count=reader_unread if mine else None,
            )

        await self._fan_out(ref.member_ids(), build)

    async def announce_changed(
        self, conversation_id: uuid.UUID, members: Iterable[uuid.UUID]
    ) -> None:
        """`conversation.changed` (no reason): the client queries the conversation again."""
        frame = f.ChatConversationChangedFrame(conversation_id=conversation_id)
        await self._fan_out(members, lambda _c: frame)
