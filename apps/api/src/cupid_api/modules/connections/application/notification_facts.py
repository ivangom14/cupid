"""Read-only facts of connections for the notifications module (Phase 12, contract 12 §2.2).

Only ids, event kinds and instants, plus the first name of the other person of an ACCESSIBLE
match (for the detailed push, resolved at send time and never stored). Nothing here reveals a
decision of the other person.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.chat_access import (
    authorize_conversations,
    members_of_matches,
)
from cupid_api.modules.connections.application.safety import ConnectVerdict, connect_verdicts
from cupid_api.modules.connections.domain.rules import OpportunityStatus, ParticipantState
from cupid_api.modules.connections.infrastructure.models import (
    EventModel,
    EvidenceModel,
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.evaluations.infrastructure.models import EvaluationModel
from cupid_api.modules.profiles.application.matchmaking_facts import public_views_many

__all__ = [
    "ConnectionEventRow",
    "available_matches",
    "events_after",
    "impact_cupids",
    "latest_event_id",
    "members_of_matches",
    "other_first_name",
    "participations_of",
    "pending_participations",
]

_EVENT_KINDS = ("recommendation_created", "match_created")


@dataclass(frozen=True, slots=True)
class ConnectionEventRow:
    id: int
    kind: str
    opportunity_id: uuid.UUID | None
    match_id: uuid.UUID | None
    occurred_at: datetime


async def events_after(
    session: AsyncSession,
    *,
    page_after: int,
    position: int,
    since: datetime,
    floor: int,
    limit: int,
) -> list[ConnectionEventRow]:
    """`recommendation_created` / `match_created` with `id > position` OR `occurred_at > since`."""
    e = EventModel
    rows = await session.execute(
        sa.select(e.id, e.kind, e.opportunity_id, e.match_id, e.occurred_at)
        .where(
            e.id > max(page_after, floor),
            sa.or_(e.id > position, e.occurred_at > since),
            e.kind.in_(_EVENT_KINDS),
        )
        .order_by(e.id)
        .limit(limit)
    )
    return [
        ConnectionEventRow(r.id, r.kind, r.opportunity_id, r.match_id, r.occurred_at)
        for r in rows.all()
    ]


async def latest_event_id(session: AsyncSession) -> int:
    latest = await session.scalar(sa.select(sa.func.coalesce(sa.func.max(EventModel.id), 0)))
    return int(latest or 0)


async def participations_of(
    session: AsyncSession, opportunity_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[uuid.UUID, uuid.UUID]]]:
    """opportunity id -> [(participation id, account id)]."""
    if not opportunity_ids:
        return {}
    p = ParticipantModel
    rows = await session.execute(
        sa.select(p.opportunity_id, p.id, p.account_id).where(
            p.opportunity_id.in_(list(opportunity_ids))
        )
    )
    out: dict[uuid.UUID, list[tuple[uuid.UUID, uuid.UUID]]] = {}
    for r in rows.all():
        out.setdefault(r.opportunity_id, []).append((r.id, r.account_id))
    return out


async def pending_participations(
    session: AsyncSession,
    account_id: uuid.UUID,
    participation_ids: Collection[uuid.UUID],
    now: datetime,
) -> set[uuid.UUID]:
    """Which of the caller's participations are still pending on an open, visible opportunity
    (not expired, already available, and the pair may still connect). Reads only."""
    if not participation_ids:
        return set()
    p, o = ParticipantModel, OpportunityModel
    rows = (
        await session.execute(
            sa.select(p.id, o.account_low, o.account_high)
            .join(o, o.id == p.opportunity_id)
            .where(
                p.id.in_(list(participation_ids)),
                p.account_id == account_id,
                p.state == ParticipantState.PENDING.value,
                o.status == OpportunityStatus.OPEN.value,
                o.available_at <= now,
                o.expires_at > now,
            )
        )
    ).all()
    verdicts = await connect_verdicts(session, [(r.account_low, r.account_high) for r in rows], now)
    return {r.id for r in rows if verdicts[(r.account_low, r.account_high)] is ConnectVerdict.OK}


async def available_matches(
    session: AsyncSession,
    account_id: uuid.UUID,
    match_ids: Collection[uuid.UUID],
    now: datetime,
) -> set[uuid.UUID]:
    """Matches of the account that are active and accessible to it right now."""
    verdicts = await authorize_conversations(session, account_id, list(match_ids), now)
    return {match_id for match_id, v in verdicts.items() if v.accessible}


async def impact_cupids(
    session: AsyncSession, match_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, set[uuid.UUID]]:
    """match id -> Cupids with a VALID `fit` vote as evidence of its opportunity, members
    excluded."""
    if not match_ids:
        return {}
    e, m = EvidenceModel, MatchModel
    rows = await session.execute(
        sa.select(m.id, e.cupid_account_id)
        .select_from(m)
        .join(e, e.opportunity_id == m.opportunity_id)
        .join(EvaluationModel, EvaluationModel.id == e.evaluation_id)
        .where(
            m.id.in_(list(match_ids)),
            e.decision == "fit",
            EvaluationModel.status == "valid",
            EvaluationModel.cupid_account_id == e.cupid_account_id,
            e.cupid_account_id != m.account_low,
            e.cupid_account_id != m.account_high,
        )
    )
    out: dict[uuid.UUID, set[uuid.UUID]] = {}
    for match_id, cupid_id in rows.all():
        out.setdefault(match_id, set()).add(cupid_id)
    return out


async def other_first_name(
    session: AsyncSession, account_id: uuid.UUID, match_id: uuid.UUID, now: datetime
) -> str | None:
    """First name of the other person of an ACCESSIBLE match of the caller (else None)."""
    verdicts = await authorize_conversations(session, account_id, [match_id], now)
    verdict = verdicts.get(match_id)
    if verdict is None or not verdict.accessible:
        return None
    profiles = await public_views_many(session, {verdict.other_id}, now.date())
    profile = profiles.get(verdict.other_id)
    return None if profile is None else profile.first_name
