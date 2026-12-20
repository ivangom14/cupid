"""Matches and connections (ADR 0020 §3, §6). OWNER: subagent B.

The ONLY writer of `matches` rows is `decisions` (creation, in the transaction of the second
acceptance). Here: reading with live authorisation, ending (unilateral, idempotent) and the
celebration flags.
"""

import base64
import binascii
import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application import operations
from cupid_api.modules.connections.application.authorization import (
    authorize_match,
    authorize_matches,
    is_member,
    public_status,
)
from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.errors import match_not_found
from cupid_api.modules.connections.application.events import EventKind, emit
from cupid_api.modules.connections.application.safety import can_connect_many
from cupid_api.modules.connections.application.views import AuthorizedMatch, OperationResult
from cupid_api.modules.connections.domain.rules import MatchEndReason, MatchStatus
from cupid_api.modules.connections.infrastructure.models import MatchModel
from cupid_api.modules.matchmaking.application import connection_hooks as hooks
from cupid_api.modules.safety.domain.vocabulary import InteractionContext

_END_KEY = "end"
_MAX_CELEBRATIONS = 100


def _encode(at: datetime, match_id: uuid.UUID) -> str:
    raw = f"{at.astimezone(UTC).isoformat()}|{match_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode(cursor: str) -> tuple[datetime, uuid.UUID] | None:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, ident = raw.split("|")
        return datetime.fromisoformat(stamp), uuid.UUID(ident)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None


def _mine(account_id: uuid.UUID) -> sa.ColumnElement[bool]:
    return sa.or_(MatchModel.account_low == account_id, MatchModel.account_high == account_id)


async def list_matches(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    cursor: str | None,
    limit: int,
    now: datetime,
) -> tuple[list[AuthorizedMatch], str | None]:
    """ACCESSIBLE active matches of the caller, newest first (keyset on `(created_at, id)`)."""
    after = _decode(cursor) if cursor else None
    out: list[AuthorizedMatch] = []
    chunk = max(limit * 2, 20)
    while len(out) <= limit:
        stmt = (
            sa.select(MatchModel)
            .where(_mine(account_id), MatchModel.status == MatchStatus.ACTIVE.value)
            .order_by(MatchModel.created_at.desc(), MatchModel.id.desc())
            .limit(chunk)
            .execution_options(populate_existing=True)
        )
        if after is not None:
            stmt = stmt.where(sa.tuple_(MatchModel.created_at, MatchModel.id) < after)
        rows = list((await session.scalars(stmt)).all())
        if not rows:
            break
        out.extend(
            a for a in await authorize_matches(session, account_id, rows, now) if a.accessible
        )
        after = (rows[-1].created_at, rows[-1].id)
        if len(rows) < chunk:
            break
    next_cursor = None
    if len(out) > limit:
        out = out[:limit]
        last = out[-1].match
        next_cursor = _encode(last.created_at, last.id)
    return out, next_cursor


async def get_match(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    match_id: uuid.UUID,
    now: datetime,
) -> AuthorizedMatch:
    """Member or 404. Shared sparks only while the connection is accessible."""
    item = await authorize_match(session, account_id, match_id, now)
    if not item.accessible:
        return item
    verdicts = await hooks.validate_members(
        session, [(item.match.account_low, item.match.account_high)], now.date(), now
    )
    verdict = verdicts[(item.match.account_low, item.match.account_high)]
    return AuthorizedMatch(
        match=item.match,
        other_id=item.other_id,
        accessible=item.accessible,
        public_status=item.public_status,
        celebrate=item.celebrate,
        sparks=hooks.shared_sparks(ctx.matchmaking, verdict),
    )


async def end_match(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    match_id: uuid.UUID,
    operation_id: uuid.UUID,
    now: datetime,
) -> OperationResult:
    """Unilateral and idempotent. The row never says who ended it on any route."""

    async def attempt() -> OperationResult:
        replay = await operations.replay_of(
            session, account_id, operation_id, "end_match", match_id, _END_KEY
        )
        if replay is not None:
            await session.rollback()
            return replay
        match = await session.scalar(
            sa.select(MatchModel)
            .where(MatchModel.id == match_id, _mine(account_id))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if match is None or not is_member(match, account_id):
            raise match_not_found()
        # A concurrent request with the same operation id may have finished while we waited.
        replay = await operations.replay_of(
            session, account_id, operation_id, "end_match", match_id, _END_KEY
        )
        if replay is not None:
            await session.rollback()
            return replay
        if match.status == MatchStatus.ACTIVE.value:
            match.status = MatchStatus.ENDED.value
            match.end_reason = MatchEndReason.ENDED_BY_PARTICIPANT.value
            match.ended_at = now
            match.ended_by = account_id  # audit / Phase 8 only: no route returns it
            emit(session, EventKind.MATCH_ENDED, now, match_id=match.id)
        # Already ended by anyone (or unavailable): nothing changes and nothing is revealed.
        shown = public_status(match.status, True)
        result = operations.store(
            session, account_id, operation_id, "end_match", match.id, _END_KEY, shown, None, now
        )
        await session.commit()
        return result

    return await operations.run_idempotent(session, attempt)


async def mark_celebrated(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    match_id: uuid.UUID,
    now: datetime,
) -> None:
    """Idempotent: the first call stamps the caller's side, later ones change nothing."""
    match = await session.scalar(
        sa.select(MatchModel).where(MatchModel.id == match_id, _mine(account_id))
    )
    if match is None:
        raise match_not_found()
    column = (
        MatchModel.low_celebrated_at
        if match.account_low == account_id
        else MatchModel.high_celebrated_at
    )
    name = "low_celebrated_at" if match.account_low == account_id else "high_celebrated_at"
    await session.execute(
        sa.update(MatchModel)
        .where(MatchModel.id == match_id, column.is_(None))
        .values({name: now})
        .execution_options(synchronize_session=False)
    )
    await session.commit()


async def pending_celebrations(
    session: AsyncSession, account_id: uuid.UUID, now: datetime | None = None
) -> int:
    """Unseen celebrations of ACCESSIBLE active matches (the app shows each once)."""
    rows = (
        await session.execute(
            sa.select(MatchModel.account_low, MatchModel.account_high)
            .where(
                _mine(account_id),
                MatchModel.status == MatchStatus.ACTIVE.value,
                sa.or_(
                    sa.and_(
                        MatchModel.account_low == account_id,
                        MatchModel.low_celebrated_at.is_(None),
                    ),
                    sa.and_(
                        MatchModel.account_high == account_id,
                        MatchModel.high_celebrated_at.is_(None),
                    ),
                ),
            )
            .limit(_MAX_CELEBRATIONS)
        )
    ).all()
    if not rows:
        return 0
    verdicts = await can_connect_many(
        session, [(r.account_low, r.account_high) for r in rows], now, InteractionContext.MATCH
    )
    return sum(1 for ok in verdicts.values() if ok)
