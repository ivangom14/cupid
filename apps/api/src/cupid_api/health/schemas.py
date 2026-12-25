from typing import Literal

from cupid_api.core.jobs import JobState
from cupid_api.core.schemas import ApiModel


class LivenessResponse(ApiModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str


class ReadinessChecks(ApiModel):
    database: Literal["ok", "unavailable"]


class ReadinessResponse(ApiModel):
    status: Literal["ok", "unavailable"]
    checks: ReadinessChecks
    # Background loops of this instance, for monitoring only: never changes `status`.
    jobs: dict[str, JobState]
