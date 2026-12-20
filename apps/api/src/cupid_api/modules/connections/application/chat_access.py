"""The ONLY door of the chat module into connections (ADR 0024 §1, contract 09 §6).

`chat` never imports matches, mapping or authorisation directly: it asks here. Authorisation is
`authorize_matches` (live: `active` match AND both accounts active AND no block AND `contact` for
both) and the other person is projected LIVE with the same signed-URL photos as «Mis conexiones».
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.authorization import authorize_matches
from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.media import MediaKind
from cupid_api.modules.connections.application.views import AuthorizedMatch
from cupid_api.modules.connections.domain.rules import MatchStatus
from cupid_api.modules.connections.infrastructure.models import EventModel, MatchModel
from cupid_api.modules.connections.presentation import schemas as s
from cupid_api.modules.connections.presentation.mapping import _photo, _side_of
from cupid_api.modules.photos.application.queries import ready_photo_refs_many
from cupid_api.modules.profiles.application.matchmaking_facts import public_views_many


@dataclass(frozen=True, slots=True)
class MatchRef:
    """An ACTIVE match of an account (accessibility not evaluated)."""

    match_id: uuid.UUID
    account_low: uuid.UUID
    account_high: uuid.UUID
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ChatPersonData:
    """What the chat shows of the other person (public card; no surname, city or ids)."""

    first_name: str
    age: int
    photo: s.ConnectionPhoto | None


@dataclass(frozen=True, slots=True)
class MatchEvent:
    """A row of the `connection_events` outbox (ids and kind only)."""

    id: int
    kind: str
    match_id: uuid.UUID | None


def _mine(account_id: uuid.UUID) -> sa.ColumnElement[bool]:
    return sa.or_(MatchModel.account_low == account_id, MatchModel.account_high == account_id)


async def match_members(
    session: AsyncSession, account_id: uuid.UUID, match_id: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID] | None:
    """`(account_low, account_high)` when `account_id` belongs to the match, else None (unknown
    and someone else's are indistinguishable). Reads only: no authorisation verdict."""
    row = (
        await session.execute(
            sa.select(MatchModel.account_low, MatchModel.account_high).where(
                MatchModel.id == match_id, _mine(account_id)
            )
        )
    ).one_or_none()
    return None if row is None else (row.account_low, row.account_high)


async def match_created_at(session: AsyncSession, match_id: uuid.UUID) -> datetime | None:
    """Creation instant of the match (the conversation's initial activity)."""
    return await session.scalar(sa.select(MatchModel.created_at).where(MatchModel.id == match_id))


async def authorize_conversations(
    session: AsyncSession, account_id: uuid.UUID, ids: Sequence[uuid.UUID], now: datetime
) -> dict[uuid.UUID, AuthorizedMatch]:
    """Live verdict per conversation id (= match id) of the caller's. Ids that are unknown or not
    the caller's are ABSENT (the caller answers the uniform 404). A fixed number of queries."""
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        return {}
    rows = list(
        (
            await session.scalars(
                sa.select(MatchModel)
                .where(MatchModel.id.in_(wanted), _mine(account_id))
                .execution_options(populate_existing=True)
            )
        ).all()
    )
    verdicts = await authorize_matches(session, account_id, rows, now)
    return {v.match.id: v for v in verdicts}


async def active_match_refs(session: AsyncSession, account_id: uuid.UUID) -> list[MatchRef]:
    """The caller's ACTIVE matches (to materialise their conversations)."""
    rows = (
        await session.execute(
            sa.select(
                MatchModel.id,
                MatchModel.account_low,
                MatchModel.account_high,
                MatchModel.created_at,
            ).where(_mine(account_id), MatchModel.status == MatchStatus.ACTIVE.value)
        )
    ).all()
    return [MatchRef(r.id, r.account_low, r.account_high, r.created_at) for r in rows]


async def chat_people(
    session: AsyncSession,
    ctx: ConnectionsContext,
    account_id: uuid.UUID,
    items: Sequence[AuthorizedMatch],
    now: datetime,
) -> dict[uuid.UUID, tuple[ChatPersonData, datetime]]:
    """The other person of each ACCESSIBLE item, projected live (same as `to_match_summaries`),
    plus the expiry of the signed photo URLs. Items whose person is no longer visible are absent."""
    accessible = [i for i in items if i.accessible]
    if not accessible:
        return {}
    others = {i.other_id for i in accessible}
    profiles = await public_views_many(session, others, now.date())
    photos = await ready_photo_refs_many(session, others)
    exp = ctx.signer.expires_at(now)
    out: dict[uuid.UUID, tuple[ChatPersonData, datetime]] = {}
    for item in accessible:
        profile = profiles.get(item.other_id)
        if profile is None:
            continue
        refs = photos.get(item.other_id, [])
        photo = (
            _photo(ctx, MediaKind.MATCHES, item.match.id, _side_of(item), refs[0], exp)
            if refs
            else None
        )
        out[item.match.id] = (ChatPersonData(profile.first_name, profile.age, photo), exp)
    return out


async def members_of_matches(
    session: AsyncSession, match_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[uuid.UUID, uuid.UUID]]:
    """`(account_low, account_high)` of each match (one query). Internal: only the socket uses it,
    to address «re-query this conversation» to the two members; never returned to clients."""
    if not match_ids:
        return {}
    rows = await session.execute(
        sa.select(MatchModel.id, MatchModel.account_low, MatchModel.account_high).where(
            MatchModel.id.in_(match_ids)
        )
    )
    return {r.id: (r.account_low, r.account_high) for r in rows.all()}


async def latest_match_event_id(session: AsyncSession) -> int:
    """Id of the newest outbox row (0 if none): where a fresh reader starts."""
    latest = await session.scalar(sa.select(sa.func.coalesce(sa.func.max(EventModel.id), 0)))
    return int(latest or 0)


async def match_events_after(session: AsyncSession, after_id: int, limit: int) -> list[MatchEvent]:
    """Outbox rows about matches after `after_id` (ascending): only ids and kind, for the socket
    to tell the clients «re-query this conversation»."""
    rows = (
        await session.execute(
            sa.select(EventModel.id, EventModel.kind, EventModel.match_id)
            .where(EventModel.id > after_id, EventModel.match_id.is_not(None))
            .order_by(EventModel.id)
            .limit(limit)
        )
    ).all()
    return [MatchEvent(r.id, r.kind, r.match_id) for r in rows]
