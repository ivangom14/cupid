"""Wire schemas of recommendations, matches and Cupid impact (Phase 7, contract 07 §5). camelCase.

Privacy (ADR 0020): a recommendation carries ONLY the caller's own decision and the other
person's public projection (first name, age, city, occupation, bio, lists, prompts, photos through
signed URLs). Never: account/photo/opportunity ids, e-mail, birth date, gender, preferences,
coordinates, distance, scores, support counters, Cupid identities, the other person's decision,
whether they viewed it, or who ended a connection.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import ConfigDict, Field
from pydantic.alias_generators import to_camel

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.profiles.domain.catalog import InterestId, LifestyleId, PromptId, TraitId
from cupid_api.modules.profiles.presentation.schemas import PhotoCrop


class ConnectionErrorCode(StrEnum):
    """`code` of the problem+json errors of the Phase 7 routes (recommendations, matches...)."""

    RECOMMENDATION_NOT_FOUND = "recommendation_not_found"  # 404: unknown OR someone else's
    RECOMMENDATION_EXPIRED = "recommendation_expired"  # 410
    RECOMMENDATION_UNAVAILABLE = "recommendation_unavailable"  # 410: no longer valid
    DECISION_CONFLICT = "decision_conflict"  # 409: another decision is in force (revert first)
    UNDO_NOT_ALLOWED = "undo_not_allowed"  # 409: not the latest / window passed / limit
    ALREADY_MATCHED = "already_matched"  # 409 (+ matchId): use «Finalizar conexión»
    OPERATION_ID_REUSED = "operation_id_reused"  # 409
    OPERATION_NOT_FOUND = "operation_not_found"  # 404
    MATCH_NOT_FOUND = "match_not_found"  # 404: unknown OR someone else's
    SEEKING_REQUIRED = "seeking_required"  # 403: the caller cannot receive recommendations
    CUPID_ROLE_REQUIRED = "cupid_role_required"  # 403 (impact)
    RATE_LIMITED = "rate_limited"  # 429 (+ retryAfterSeconds)


class ConnectionProblem(ApiModel):
    """RFC 9457 problem of the connection routes."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str | None
    code: ConnectionErrorCode | None = None
    retry_after_seconds: int | None = None
    match_id: UUID | None = None


class RecommendationEligibility(StrEnum):
    """Why the caller does (not) receive recommendations (natural states in the app)."""

    READY = "ready"
    NOT_SEEKING = "not_seeking"  # «Busco pareja» off
    CONSENT_REQUIRED = "consent_required"  # sensitive-data consent missing
    PROFILE_INCOMPLETE = "profile_incomplete"  # not visible yet (photos, preferences…)
    RESTRICTED = "restricted"  # Phase 8: a measure on the caller's own account (never others')


class RecommendationState(StrEnum):
    """The CALLER's own decision. Never the other person's."""

    PENDING = "pending"
    INTERESTED = "interested"
    DECLINED = "declined"


class RecommendationOrigin(StrEnum):
    COMMUNITY = "community"  # backed by the Cupids' community support (the only origin)


class DecisionKind(StrEnum):
    INTERESTED = "interested"  # «Me interesa»
    DECLINED = "declined"  # «Descartar»


class OperationKind(StrEnum):
    DECIDE = "decide"
    UNDO = "undo"
    WITHDRAW = "withdraw"
    RECOVER = "recover"
    END_MATCH = "end_match"


class ConnectionSparkKind(StrEnum):
    INTEREST = "interest"
    LIFESTYLE = "lifestyle"
    TRAIT = "trait"
    NEARBY = "nearby"


class ConnectionSpark(ApiModel):
    """A real coincidence declared by BOTH people («Chispas en común»)."""

    kind: ConnectionSparkKind
    id: str | None
    label: str


class MediaUrls(ApiModel):
    """Relative signed URLs (valid until `mediaExpiresAt`)."""

    full: str
    thumb: str


class ConnectionPhoto(ApiModel):
    position: int
    width: int
    height: int
    crop: PhotoCrop | None
    urls: MediaUrls


class PersonPrompt(ApiModel):
    question_id: PromptId
    answer: str


class PersonProfile(ApiModel):
    """Public projection of the other person (no surname, no distance, no identifiers)."""

    first_name: str
    age: int
    city: str | None
    occupation: str | None
    bio: str
    interests: list[InterestId]
    lifestyle: list[LifestyleId]
    traits: list[TraitId]
    prompts: list[PersonPrompt]
    photos: list[ConnectionPhoto]


class Recommendation(ApiModel):
    """One recommendation of the caller. `id` is THEIR handle (the other person has another)."""

    id: UUID
    state: RecommendationState
    origin: RecommendationOrigin
    available_at: datetime
    expires_at: datetime
    decided_at: datetime | None
    viewed_at: datetime | None
    person: PersonProfile
    sparks: list[ConnectionSpark]
    can_undo: bool  # the latest own decision, still within the undo window
    can_withdraw: bool
    can_recover: bool
    media_expires_at: datetime


class RecommendationFeed(ApiModel):
    """`items`: undecided recommendations, best first (at most `limit`). `reviewed`: the caller's
    decided recommendations whose opportunity is still open (interest waiting / recoverable)."""

    eligibility: RecommendationEligibility
    items: list[Recommendation]
    reviewed: list[Recommendation]
    has_more: bool
    # Unseen match celebrations of the caller (the app shows each once; ADR 0020 §6).
    pending_celebrations: int = Field(ge=0)


class DecisionRequest(ApiModel):
    """`operationId` is generated by the client ONCE per decision and repeated on retries."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    decision: DecisionKind
    operation_id: UUID


class OperationRequest(ApiModel):
    """Body of undo / withdraw / recover / end (idempotent by `operationId`)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    operation_id: UUID


class MatchStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"  # no longer active (who ended it is never said)
    RESTRICTED = "restricted"  # Phase 8: shown only to the person under a `contact` measure
    UNAVAILABLE = "unavailable"  # account deleted/disabled (or the OTHER person restricted)


class ConnectionReceipt(ApiModel):
    """Result of a state-changing operation (the ORIGINAL result when `replayed`). `matchId` is
    set only when THIS operation created the match or found it already created."""

    operation_id: UUID
    kind: OperationKind
    recommendation_id: UUID | None
    state: RecommendationState | None
    match_id: UUID | None
    match_status: MatchStatus | None
    recorded_at: datetime
    replayed: bool


class PersonCard(ApiModel):
    first_name: str
    age: int
    city: str | None
    photo: ConnectionPhoto | None


class MatchSummary(ApiModel):
    id: UUID
    status: MatchStatus
    created_at: datetime
    person: PersonCard
    celebrate: bool  # the caller has not seen the celebration yet
    media_expires_at: datetime


class MatchPage(ApiModel):
    items: list[MatchSummary]
    next_cursor: str | None


class ChatCapability(ApiModel):
    """Phase 9: `true` while the connection is accessible (the conversation has the match's id)."""

    available: bool = False


class MatchDetail(ApiModel):
    id: UUID
    status: MatchStatus
    created_at: datetime
    person: PersonProfile | None  # None unless the connection is active and authorised
    sparks: list[ConnectionSpark]
    chat: ChatCapability
    media_expires_at: datetime | None


class CupidImpact(ApiModel):
    """The caller's OWN aggregate impact as a Cupid. No lists, names, dates per pair, whether a
    connection is still active or who ended it (ADR 0020 §10)."""

    evaluated: int = Field(ge=0)
    fits: int = Field(ge=0)
    supported_pairs: int = Field(ge=0)  # supported pairs where the caller sent a Flechazo
    recommendations: int = Field(ge=0)  # community recommendations backed by the caller's Flechazo
    connections: int = Field(ge=0)  # matches born from those recommendations
    attribution_version: str


FeedLimit = Annotated[int, Field(ge=1, le=10)]
