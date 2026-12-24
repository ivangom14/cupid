"""Wire schemas of the reputation routes (Phase 10, contract 10 §5). camelCase JSON.

Privacy (ADR 0025 §9): no route returns account ids (other Cupids are a random `handle`), the
internal score, counts of conversations or feedback, who declined anything, or any per-pair data.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.reputation.domain.vocabulary import (
    BadgeCategory,
    Feedback,
    LevelId,
    MessageKey,
    Requirement,
    Tier,
    Trend,
)


class ReputationErrorCode(StrEnum):
    CUPID_ROLE_REQUIRED = "cupid_role_required"  # 403: the caller has no Cupid role
    CUPID_NOT_FOUND = "cupid_not_found"  # 404: unknown handle OR not in the current ranking
    MATCH_NOT_FOUND = "match_not_found"  # 404: unknown OR someone else's match
    MATCH_UNAVAILABLE = "match_unavailable"  # 410: the connection is no longer accessible
    INVALID_CURSOR = "invalid_cursor"  # 422
    RATE_LIMITED = "rate_limited"  # 429 (+ retryAfterSeconds)


class ReputationProblem(ApiModel):
    """RFC 9457 problem of the reputation routes."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str | None
    code: ReputationErrorCode | None = None
    retry_after_seconds: int | None = None


class LevelRequirement(ApiModel):
    """One requirement of the NEXT level. `current`/`target` are null for `quality` and
    `conversations`, which are only ever reported as met or not."""

    id: Requirement
    current: int | None = Field(default=None, ge=0)
    target: int | None = Field(default=None, ge=0)
    met: bool


class LevelProgress(ApiModel):
    next_level: LevelId | None  # null at the top level
    requirements: list[LevelRequirement]
    fraction: float = Field(ge=0, le=1)  # coarse (5 % steps): only for the progress bar


class OwnReputationStats(ApiModel):
    """The caller's own, visible aggregates (same notions as «Mi impacto»)."""

    recommendations: int = Field(ge=0)
    connections: int = Field(ge=0)  # counted mutual acceptances
    months: int = Field(ge=0)  # distinct months with a connection


class EarnedBadge(ApiModel):
    id: str
    earned_at: datetime


RankingMissing = Literal["level", "results", "paused", "review"]


class RankingStatus(ApiModel):
    participating: bool  # the caller opted in (voluntary, revocable)
    eligible: bool  # would appear now if participating
    missing: list[RankingMissing]  # what is lacking (own state only)
    available: bool  # the ranking exists (enough eligible Cupids)
    position: int | None = Field(default=None, ge=1)
    position_delta: int | None = None  # positive = climbed (vs. ~7 days ago); null = no history


class MyReputation(ApiModel):
    level: LevelId
    level_since: datetime | None
    tier: Tier
    trend: Trend | None
    message: MessageKey
    paused: bool  # a moderation restriction freezes reputation (no gains, no ranking)
    progress: LevelProgress
    stats: OwnReputationStats
    badges_earned: int = Field(ge=0)
    badges_total: int = Field(ge=0)
    recent_badges: list[EarnedBadge]  # newest first, at most 3
    ranking: RankingStatus
    computed_at: datetime | None
    policy_version: str
    catalog_version: str


class ReputationHistoryPoint(ApiModel):
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    level: LevelId
    tier: Tier


class LevelChange(ApiModel):
    at: datetime
    from_level: LevelId | None
    to_level: LevelId


class ReputationHistory(ApiModel):
    points: list[ReputationHistoryPoint]  # oldest first, last 12 months with data
    level_changes: list[LevelChange]  # newest first, at most 10


class BadgeView(ApiModel):
    id: str
    category: BadgeCategory
    icon: str
    name: str
    description: str
    how_to: str
    earned: bool
    earned_at: datetime | None
    progress: float | None = Field(default=None, ge=0, le=1)  # visible metrics only; unearned


class BadgeCatalog(ApiModel):
    catalog_version: str
    items: list[BadgeView]


class RankingEntry(ApiModel):
    position: int = Field(ge=1)
    handle: UUID  # random public handle (never an account id; changes when re-joining)
    first_name: str
    level: LevelId
    tier: Tier
    featured_badges: list[str]
    position_delta: int | None
    is_new: bool
    is_me: bool


class RankingMe(ApiModel):
    position: int = Field(ge=1)
    handle: UUID


class RankingPage(ApiModel):
    available: bool  # false ⇒ not enough eligible Cupids (no artificial list)
    generated_at: datetime | None
    total: int = Field(ge=0)
    items: list[RankingEntry]
    next_cursor: str | None
    me: RankingMe | None


class PublicCupidReputation(ApiModel):
    handle: UUID
    first_name: str
    level: LevelId
    tier: Tier
    position: int = Field(ge=1)
    badges: list[EarnedBadge]
    is_me: bool


class RankingParticipationIn(ApiModel):
    participate: bool


class RecommendationFeedbackIn(ApiModel):
    value: Feedback


class RecommendationFeedbackView(ApiModel):
    """The caller's own private answer about the recommendation behind one of their connections."""

    value: Feedback | None
    updated_at: datetime | None


RankingLimit = Annotated[int, Field(ge=1, le=50)]
