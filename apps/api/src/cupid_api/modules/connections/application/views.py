"""Application-level results shared by the use cases and the presentation mapping (contract 07 §6).

They carry ORM rows of the caller's own participation/match plus what the mapping needs to
project the other person live. Nothing here is ever serialised as-is.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from cupid_api.modules.connections.infrastructure.models import (
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.connections.presentation.schemas import RecommendationEligibility
from cupid_api.modules.matchmaking.domain.model import Spark


@dataclass(frozen=True, slots=True)
class DeliveredRecommendation:
    participant: ParticipantModel  # the caller's own row
    opportunity: OpportunityModel
    other_id: uuid.UUID
    sparks: list[Spark]
    can_undo: bool
    can_withdraw: bool
    can_recover: bool


@dataclass(frozen=True, slots=True)
class Feed:
    eligibility: RecommendationEligibility
    items: list[DeliveredRecommendation] = field(default_factory=list)
    reviewed: list[DeliveredRecommendation] = field(default_factory=list)
    has_more: bool = False
    pending_celebrations: int = 0


@dataclass(frozen=True, slots=True)
class OperationResult:
    """Outcome of decide / undo / withdraw / recover / end (stored for idempotent replays)."""

    operation_id: uuid.UUID
    kind: str  # OperationKind value
    recommendation_id: uuid.UUID | None
    state: str | None  # ParticipantState value
    match_id: uuid.UUID | None
    match_status: str | None  # public MatchStatus value
    recorded_at: datetime
    replayed: bool


@dataclass(frozen=True, slots=True)
class AuthorizedMatch:
    """A match the caller belongs to, with the live authorisation verdict (ADR 0020 §6)."""

    match: MatchModel
    other_id: uuid.UUID
    accessible: bool  # active AND both accounts active AND `can_connect`
    public_status: str  # 'active' | 'ended' | 'unavailable'
    celebrate: bool
    sparks: list[Spark] = field(default_factory=list)
