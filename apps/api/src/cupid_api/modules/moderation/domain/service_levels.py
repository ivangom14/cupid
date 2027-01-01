"""First-review targets per priority (`sla-1`). PROVISIONAL: pending the owner's decision; they
only guide the queue (no automatic effect). Changing a target requires a new version."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from cupid_api.modules.moderation.domain.vocabulary import (
    OPEN_CASE_STATUSES,
    CaseStatus,
    Priority,
)

SLA_POLICY_VERSION = "sla-1"
FIRST_REVIEW_TARGETS: dict[Priority, timedelta] = {
    Priority.CRITICAL: timedelta(hours=4),
    Priority.HIGH: timedelta(hours=24),
    Priority.NORMAL: timedelta(hours=72),
    Priority.LOW: timedelta(hours=168),
}


@dataclass(frozen=True)
class ServiceLevel:
    age_hours: int
    due_at: datetime
    overdue: bool  # open, never reviewed and past the target


def service_level(
    priority: int,
    status: str,
    created_at: datetime,
    first_reviewed_at: datetime | None,
    now: datetime,
) -> ServiceLevel:
    due_at = created_at + FIRST_REVIEW_TARGETS[Priority(priority)]
    overdue = (
        first_reviewed_at is None and CaseStatus(status) in OPEN_CASE_STATUSES and now > due_at
    )
    age = max(0, int((now - created_at).total_seconds() // 3600))
    return ServiceLevel(age, due_at, overdue)
