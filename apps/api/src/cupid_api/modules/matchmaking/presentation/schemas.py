"""Wire schemas of the Cupid assignment API (Phase 5, contract §4). camelCase, problem+json errors.

Privacy (contract §6): a pair member carries ONLY what a Cupid needs to judge the pair. Never the
account id, e-mail, birth date, gender, preferences, coordinates, distance, scores, buckets,
exposure or anything about other Cupids. Photos are reachable only through assignment-bound,
short-lived signed URLs (no photo id, no storage key).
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


class MatchmakingErrorCode(StrEnum):
    """`code` of the problem+json errors of /cupid/* (Phase 5)."""

    CUPID_ROLE_REQUIRED = "cupid_role_required"  # 403: no Cupid role or Cupid profile incomplete
    ASSIGNMENT_NOT_FOUND = "assignment_not_found"  # 404: unknown OR someone else's (same answer)
    ASSIGNMENT_EXPIRED = "assignment_expired"  # 410
    ASSIGNMENT_UNAVAILABLE = "assignment_unavailable"  # 410: the pair is no longer authorised
    RATE_LIMITED = "rate_limited"  # 429 (+ retryAfterSeconds)
    # Phase 6 (evaluations, contract 06 §3)
    EVALUATION_CONFLICT = "evaluation_conflict"  # 409: a different decision is already recorded
    OPERATION_ID_REUSED = "operation_id_reused"  # 409: operationId used for another evaluation
    OPERATION_NOT_FOUND = "operation_not_found"  # 404: unknown operation (or someone else's)
    DAILY_LIMIT_REACHED = "daily_limit_reached"  # 429: daily evaluation cap (+ retryAfterSeconds)


class MatchmakingProblem(ApiModel):
    """RFC 9457 problem of the matchmaking routes."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str | None
    code: MatchmakingErrorCode | None = None
    retry_after_seconds: int | None = None


class AssignmentStatus(StrEnum):
    """Public subset: only OPEN assignments are ever returned to their Cupid."""

    ASSIGNED = "assigned"  # handed to the device (prefetched ones too): NOT a view
    VIEWED = "viewed"  # the app confirmed it was actually shown on screen


class PairSlot(StrEnum):
    FIRST = "first"
    SECOND = "second"


class SparkKind(StrEnum):
    INTEREST = "interest"
    LIFESTYLE = "lifestyle"
    TRAIT = "trait"
    NEARBY = "nearby"


class Spark(ApiModel):
    """A real coincidence declared by BOTH people. `id` = catalog id (null for `nearby`)."""

    kind: SparkKind
    id: str | None
    label: str


class AssignmentPhotoUrls(ApiModel):
    """Relative, assignment-bound signed URLs (valid until `mediaExpiresAt`)."""

    full: str
    thumb: str


class AssignmentPhoto(ApiModel):
    position: int
    width: int
    height: int
    crop: PhotoCrop | None
    urls: AssignmentPhotoUrls


class MemberPrompt(ApiModel):
    question_id: PromptId
    answer: str


class PairMember(ApiModel):
    """Public profile of one person of the pair (no surname, no distance, no identifiers)."""

    slot: PairSlot
    first_name: str
    age: int
    city: str | None
    occupation: str | None
    bio: str
    interests: list[InterestId]
    lifestyle: list[LifestyleId]
    traits: list[TraitId]
    prompts: list[MemberPrompt]
    photos: list[AssignmentPhoto]


class CupidAssignment(ApiModel):
    """One pair authorised for this Cupid. `id` is the only handle the client ever needs."""

    id: UUID
    status: AssignmentStatus
    assigned_at: datetime
    expires_at: datetime
    viewed_at: datetime | None
    first: PairMember
    second: PairMember
    sparks: list[Spark]
    media_expires_at: datetime


class CupidAssignmentBatch(ApiModel):
    """The Cupid's open assignments, oldest first (the first one is the one to show)."""

    items: list[CupidAssignment]
    # True when no more pairs can be handed out right now (natural empty state, not an error).
    exhausted: bool
    max_open: int


class AssignmentRequest(ApiModel):
    """Body of `POST /cupid/assignments` (top-up). Unknown fields ⇒ 422."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    # How many OPEN assignments the device wants in total (current + prefetch); capped by max_open.
    want: Annotated[int, Field(ge=1, le=5)] = 2
