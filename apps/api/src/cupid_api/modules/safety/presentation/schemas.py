"""Wire schemas of the safety API (Phase 8, contract 08 §A4). camelCase.

`BlockOut` never carries an account id or a photo: only an opaque block id, the blocked person's
first name (live, from the public profile) and where the block was made.
"""

from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.safety.domain.errors import SafetyErrorCode
from cupid_api.modules.safety.domain.vocabulary import BlockSource, Capability, TargetKind


class SafetyProblem(ApiModel):
    """RFC 9457 problem of the safety routes."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str | None
    code: SafetyErrorCode | None = None
    retry_after_seconds: int | None = None


class TargetRefIn(ApiModel):
    """A handle the caller legitimately holds (never another person's account id)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    kind: TargetKind
    id: UUID
    side: str | None = Field(default=None, pattern="^[ab]$")
    via: TargetKind | None = None
    position: int | None = Field(default=None, ge=0, le=5)

    @model_validator(mode="after")
    def _coherent(self) -> "TargetRefIn":
        """`side` only names a member of an assignment; `position` only a photo; `via` only the
        interaction a photo/profile is reached through (never a photo of its own)."""
        if self.side is not None and TargetKind.ASSIGNMENT_MEMBER not in (self.kind, self.via):
            raise ValueError("side is only valid for assignment_member")
        if self.position is not None and self.kind is not TargetKind.PHOTO:
            raise ValueError("position is only valid for photo")
        if self.via is not None and self.kind not in (TargetKind.PHOTO, TargetKind.PROFILE):
            raise ValueError("via is only valid for photo and profile")
        return self


class BlockRequest(ApiModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    target: TargetRefIn
    operation_id: UUID


class BlockedPerson(ApiModel):
    first_name: str | None


class BlockOut(ApiModel):
    id: UUID
    created_at: datetime
    person: BlockedPerson
    source: BlockSource


class BlockPage(ApiModel):
    items: list[BlockOut]
    next_cursor: str | None


class SafetyStatus(ApiModel):
    """The caller's OWN state (never anybody else's)."""

    suspended: bool
    restricted: list[Capability]
    policy_version: str


class CenterNorm(ApiModel):
    id: str
    title: str
    body: str


class CenterHelpLine(ApiModel):
    id: str
    title: str
    body: str
    phone: str | None
    emergency: bool


class SafetyCenter(ApiModel):
    version: str
    draft: bool  # the legal wording is provisional until reviewed
    draft_notice: str
    norms: list[CenterNorm]
    tips: list[CenterNorm]
    help_lines: list[CenterHelpLine]
    emergency_notice: str
