"""Read-only facts of connections for the reputation module (Phase 10, contract 10 §2.2).

Set-based queries, no writes, no N+1. Connections does not import reputation: it returns its own
plain records and reputation maps them to its domain. Only ids, states and instants leave here.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.authorization import authorize_match
from cupid_api.modules.connections.application.errors import ConnectionError_
from cupid_api.modules.connections.infrastructure.models import (
    EventModel,
    EvidenceModel,
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.evaluations.infrastructure.models import EvaluationModel

_E = EvidenceModel
_O = OpportunityModel
_M = MatchModel

Side = Literal["low", "high"]


@dataclass(frozen=True, slots=True)
class ContributionRow:
    """One VALID `fit` vote of a Cupid referenced by the evidence of an opportunity (`attr-1`)."""

    opportunity_id: uuid.UUID
    member_low: uuid.UUID
    member_high: uuid.UUID
    status: str
    close_reason: str | None
    nobody_decided: bool  # no participation ever left `pending`
    resolved_at: datetime | None  # matched_at or closed_at
    match_id: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class OutboxRow:
    id: int
    opportunity_id: uuid.UUID | None
    match_id: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class FeedbackAccess:
    side: Side
    accessible: bool
    account_low: uuid.UUID
    account_high: uuid.UUID
    opportunity_id: uuid.UUID | None


def _valid_fit(fraud_since: datetime | None = None) -> sa.ColumnElement[bool]:
    valid = EvaluationModel.status == "valid"
    if fraud_since is not None:  # counterfactual: as if those fraud invalidations never happened
        valid = sa.or_(
            valid,
            sa.and_(
                EvaluationModel.invalid_reason == "fraud_confirmed",
                EvaluationModel.invalidated_at >= fraud_since,
            ),
        )
    return sa.and_(
        _E.decision == "fit",
        valid,
        EvaluationModel.cupid_account_id == _E.cupid_account_id,
    )


async def contributions_of(
    session: AsyncSession, cupid_id: uuid.UUID, *, fraud_since: datetime | None = None
) -> list[ContributionRow]:
    """Valid `fit` contributions. `fraud_since` also counts votes invalidated for fraud at or
    after that instant: used only to tell whether fraud is what made a badge stop holding."""
    decided = sa.exists().where(
        ParticipantModel.opportunity_id == _O.id, ParticipantModel.state != "pending"
    )
    rows = await session.execute(
        sa.select(
            _O.id,
            _O.account_low,
            _O.account_high,
            _O.status,
            _O.close_reason,
            _O.matched_at,
            _O.closed_at,
            _M.id.label("match_id"),
            (~decided).label("nobody_decided"),
        )
        .select_from(_E)
        .join(EvaluationModel, EvaluationModel.id == _E.evaluation_id)
        .join(_O, _O.id == _E.opportunity_id)
        .outerjoin(_M, _M.opportunity_id == _O.id)
        .where(_E.cupid_account_id == cupid_id, _valid_fit(fraud_since))
        .order_by(_O.id)
    )
    return [
        ContributionRow(
            opportunity_id=r.id,
            member_low=r.account_low,
            member_high=r.account_high,
            status=r.status,
            close_reason=r.close_reason,
            nobody_decided=bool(r.nobody_decided),
            resolved_at=r.matched_at or r.closed_at,
            match_id=r.match_id,
        )
        for r in rows.all()
    ]


async def contacts_of(session: AsyncSession, cupid_id: uuid.UUID) -> frozenset[uuid.UUID]:
    """Accounts the person has (or had) a match with, whatever its state."""
    rows = await session.execute(
        sa.union(
            sa.select(_M.account_high).where(_M.account_low == cupid_id),
            sa.select(_M.account_low).where(_M.account_high == cupid_id),
        )
    )
    return frozenset(r[0] for r in rows.all())


async def crediting_back(
    session: AsyncSession, cupid_id: uuid.UUID, members: Collection[uuid.UUID]
) -> frozenset[uuid.UUID]:
    """Which of `members`, as Cupids, hold a valid `fit` on a matched opportunity of `cupid_id`."""
    if not members:
        return frozenset()
    rows = await session.scalars(
        sa.select(_E.cupid_account_id)
        .select_from(_E)
        .join(EvaluationModel, EvaluationModel.id == _E.evaluation_id)
        .join(_O, _O.id == _E.opportunity_id)
        .where(
            _E.cupid_account_id.in_(list(members)),
            _valid_fit(),
            _O.status == "matched",
            sa.or_(_O.account_low == cupid_id, _O.account_high == cupid_id),
        )
        .distinct()
    )
    return frozenset(rows.all())


async def cupids_for_opportunities(
    session: AsyncSession, ids: Collection[uuid.UUID]
) -> set[uuid.UUID]:
    """Cupids with `fit` evidence on any of them (valid or not: an invalidation also matters)."""
    if not ids:
        return set()
    rows = await session.scalars(
        sa.select(_E.cupid_account_id)
        .where(_E.opportunity_id.in_(list(ids)), _E.decision == "fit")
        .distinct()
    )
    return set(rows.all())


async def cupids_for_matches(session: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    if not ids:
        return set()
    rows = await session.scalars(
        sa.select(_E.cupid_account_id)
        .join(_M, _M.opportunity_id == _E.opportunity_id)
        .where(_M.id.in_(list(ids)), _E.decision == "fit")
        .distinct()
    )
    return set(rows.all())


async def cupids_with_evidence(session: AsyncSession) -> set[uuid.UUID]:
    """Every Cupid with `fit` evidence (safety sweep)."""
    rows = await session.scalars(
        sa.select(_E.cupid_account_id).where(_E.decision == "fit").distinct()
    )
    return set(rows.all())


async def cupids_affected_by_account(
    session: AsyncSession, account_id: uuid.UUID
) -> set[uuid.UUID]:
    """Cupids with evidence on opportunities of that person (to mark before they are erased)."""
    rows = await session.scalars(
        sa.select(_E.cupid_account_id)
        .join(_O, _O.id == _E.opportunity_id)
        .where(
            _E.decision == "fit",
            sa.or_(_O.account_low == account_id, _O.account_high == account_id),
        )
        .distinct()
    )
    return set(rows.all())


async def opportunity_events_after(
    session: AsyncSession, after_id: int, limit: int
) -> list[OutboxRow]:
    rows = await session.execute(
        sa.select(EventModel.id, EventModel.opportunity_id, EventModel.match_id)
        .where(EventModel.id > after_id)
        .order_by(EventModel.id)
        .limit(limit)
    )
    return [OutboxRow(r.id, r.opportunity_id, r.match_id) for r in rows.all()]


async def latest_event_id(session: AsyncSession) -> int:
    latest = await session.scalar(sa.select(sa.func.coalesce(sa.func.max(EventModel.id), 0)))
    return int(latest or 0)


async def feedback_access(
    session: AsyncSession, account_id: uuid.UUID, match_id: uuid.UUID, now: datetime
) -> FeedbackAccess | None:
    """The caller's side of a connection, authorised LIVE (`authorize_match`). None for unknown or
    someone else's match (indistinguishable); `accessible=False` for a member without access."""
    try:
        authorized = await authorize_match(session, account_id, match_id, now)
    except ConnectionError_:
        return None
    match = authorized.match
    return FeedbackAccess(
        side="low" if match.account_low == account_id else "high",
        accessible=authorized.accessible,
        account_low=match.account_low,
        account_high=match.account_high,
        opportunity_id=match.opportunity_id,
    )


async def matches_of(session: AsyncSession, account_id: uuid.UUID) -> list[tuple[uuid.UUID, Side]]:
    """(match id, the account's side) of every match of the person (account deletion)."""
    rows = await session.execute(
        sa.select(_M.id, _M.account_low).where(
            sa.or_(_M.account_low == account_id, _M.account_high == account_id)
        )
    )
    return [(r.id, "low" if r.account_low == account_id else "high") for r in rows.all()]
