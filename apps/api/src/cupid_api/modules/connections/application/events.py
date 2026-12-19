"""Transactional outbox of the module (ADR 0020 §8): ids and kind only; no consumers yet."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.infrastructure.models import EventModel


class EventKind(StrEnum):
    RECOMMENDATION_CREATED = "recommendation_created"
    DECISION_RECORDED = "decision_recorded"
    RECOMMENDATION_EXPIRED = "recommendation_expired"
    RECOMMENDATION_INVALIDATED = "recommendation_invalidated"
    MATCH_CREATED = "match_created"
    MATCH_ENDED = "match_ended"
    MATCH_UNAVAILABLE = "match_unavailable"
    CONTRIBUTION_RECORDED = "contribution_recorded"


def emit(
    session: AsyncSession,
    kind: EventKind,
    now: datetime,
    *,
    opportunity_id: uuid.UUID | None = None,
    match_id: uuid.UUID | None = None,
) -> None:
    """Add one event row to the caller's transaction (never commits)."""
    session.add(
        EventModel(
            kind=kind.value, opportunity_id=opportunity_id, match_id=match_id, occurred_at=now
        )
    )
