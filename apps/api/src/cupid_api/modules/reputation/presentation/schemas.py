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
from cupid_api.modules.reputation.domain.rewards import (
    Benefit,
    PublicRevokeReason,
    RequirementKind,
    RewardCategory,
    RewardKind,
    RewardState,
)
from cupid_api.modules.reputation.domain.spotlight import SpotlightSection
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
    REWARD_NOT_FOUND = "reward_not_found"  # 404: unknown reward id (Phase 11)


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
    """Public card of a Cupid who chose to be public (ranking and/or «Descubrir Cupidos»)."""

    handle: UUID
    first_name: str
    level: LevelId
    tier: Tier
    position: int | None = Field(default=None, ge=1)  # null: not in the current ranking
    badges: list[EarnedBadge]
    recognitions: list[Benefit] = Field(default_factory=list)  # public marks of rewards
    spotlight: SpotlightSection | None = None  # featured right now in this section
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


# --- Phase 11: rewards and «Descubrir Cupidos» (ADR 0026, contract 11 §5) -----------------------


class RewardRequirementView(ApiModel):
    """One unlock condition, in terms the Cupid already sees (level, badges). Never a score."""

    kind: RequirementKind
    level: LevelId | None = None  # min_level / max_level
    badge: str | None = None  # badge id of `badges-1`
    met: bool


class RewardGrantView(ApiModel):
    """One grant of a reward to the caller (rows of the history). `id` is the grant's own id."""

    id: UUID
    reward_id: str
    occurrence: str  # "once" or "level-N" (per-level rewards)
    state: RewardState
    unlocked_at: datetime
    starts_at: datetime | None
    ends_at: datetime | None
    revoked_at: datetime | None
    revoke_reason: PublicRevokeReason | None  # general reason only
    seen: bool


class RewardView(ApiModel):
    id: str
    category: RewardCategory
    kind: RewardKind
    benefit: Benefit
    icon: str
    name: str
    description: str
    benefit_text: str
    how_to: str
    duration_days: int | None
    repeatable: bool  # once per level reached
    stackable: Literal[False] = False  # two windows never add exposure
    public: bool  # a mark on the public card (only where the Cupid chose to be public)
    state: RewardState
    requirements: list[RewardRequirementView]
    current: RewardGrantView | None  # the most relevant grant (null if never unlocked)
    times_unlocked: int = Field(ge=0)


class SpotlightStatus(ApiModel):
    participating: bool  # «Aparecer en Descubrir Cupidos» (voluntary, revocable)
    eligible_sections: list[SpotlightSection]  # from active visibility rewards
    featured_now: SpotlightSection | None  # in the current run (live)
    missing: list[Literal["reward", "participation", "paused", "review", "profile"]]


class RewardsOverview(ApiModel):
    catalog_version: str
    policy_version: str
    paused: bool  # a moderation measure freezes reputation and its benefits
    on_hold: bool  # after an integrity review no new reward is granted for a while (no detail)
    level: LevelId
    items: list[RewardView]  # catalog order
    active_count: int = Field(ge=0)
    unlocked_count: int = Field(ge=0)  # ever unlocked and not revoked
    next_reward: str | None  # id of the closest locked reward (the app explains what is missing)
    celebrate: list[RewardGrantView]  # unseen unlocks (show once, then PUT /seen)
    spotlight: SpotlightStatus


class RewardDetail(ApiModel):
    reward: RewardView
    grants: list[RewardGrantView]  # newest first (all of this reward)


class RewardHistoryPage(ApiModel):
    items: list[RewardGrantView]  # newest first
    next_cursor: str | None


class RewardsSeenIn(ApiModel):
    grant_ids: list[UUID] = Field(min_length=1, max_length=20)


class RewardsSeenOut(ApiModel):
    acknowledged: int = Field(ge=0)  # grants of the caller marked now (others are ignored)


class SpotlightParticipationIn(ApiModel):
    participate: bool


class SpotlightCupid(ApiModel):
    handle: UUID
    first_name: str
    level: LevelId
    tier: Tier
    featured_badges: list[str]
    recognitions: list[Benefit]


class DiscoverSection(ApiModel):
    id: SpotlightSection
    items: list[SpotlightCupid]  # bounded by the policy's slots (no pagination needed)


class DiscoverPage(ApiModel):
    available: bool  # false ⇒ nobody to feature right now
    generated_at: datetime | None
    next_refresh_at: datetime | None
    sections: list[DiscoverSection]  # only non-empty ones
