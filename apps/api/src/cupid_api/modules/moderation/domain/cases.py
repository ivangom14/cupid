"""Case state machine, grouping key and priority (ADR 0022 §4-§5). Pure: no I/O."""

from collections.abc import Iterable
from dataclasses import dataclass

from cupid_api.modules.moderation.domain.categories import CATEGORIES
from cupid_api.modules.moderation.domain.vocabulary import (
    OPEN_CASE_STATUSES,
    ActionKind,
    CaseStatus,
    CaseSubject,
    ReportCategory,
    ReportStatus,
)
from cupid_api.modules.safety.domain.vocabulary import TargetKind

S = CaseStatus

# (from, to) -> permission needed. Resolving also needs a recorded decision (see below).
TRANSITIONS: dict[tuple[CaseStatus, CaseStatus], str] = {
    (S.OPEN, S.IN_REVIEW): "case.transition",
    (S.OPEN, S.ESCALATED): "case.transition",
    (S.IN_REVIEW, S.AWAITING_INFO): "case.transition",
    (S.IN_REVIEW, S.ESCALATED): "case.transition",
    (S.IN_REVIEW, S.RESOLVED_NO_VIOLATION): "case.transition",
    (S.IN_REVIEW, S.RESOLVED_ACTIONED): "case.transition",
    (S.AWAITING_INFO, S.IN_REVIEW): "case.transition",
    (S.AWAITING_INFO, S.ESCALATED): "case.transition",
    (S.ESCALATED, S.IN_REVIEW): "case.reopen",  # a supervisor takes it
    (S.RESOLVED_NO_VIOLATION, S.CLOSED): "case.transition",
    (S.RESOLVED_ACTIONED, S.CLOSED): "case.transition",
    (S.RESOLVED_NO_VIOLATION, S.IN_REVIEW): "case.reopen",
    (S.RESOLVED_ACTIONED, S.IN_REVIEW): "case.reopen",
}
RESOLVED = frozenset({S.RESOLVED_NO_VIOLATION, S.RESOLVED_ACTIONED})


def transition_permission(source: CaseStatus, target: CaseStatus) -> str | None:
    """Permission needed for the transition, or None when it does not exist."""
    return TRANSITIONS.get((source, target))


def decision_allows(target: CaseStatus, decision: str | None) -> bool:
    """Resolving needs a decision consistent with the outcome."""
    if target == S.RESOLVED_NO_VIOLATION:
        return decision == ActionKind.NO_VIOLATION.value
    if target == S.RESOLVED_ACTIONED:
        return decision is not None and decision != ActionKind.NO_VIOLATION.value
    return True


def report_status_for(case_status: CaseStatus) -> ReportStatus:
    if case_status == S.OPEN:
        return ReportStatus.RECEIVED
    if case_status in OPEN_CASE_STATUSES:
        return ReportStatus.IN_REVIEW
    return ReportStatus.CLOSED


def case_subject(kind: TargetKind) -> CaseSubject:
    """Photos are cases of their own (per photo); people and profiles group by account."""
    return CaseSubject.PHOTO if kind == TargetKind.PHOTO else CaseSubject.ACCOUNT


def case_priority(categories: Iterable[ReportCategory]) -> int:
    """The most serious report of the case; it never lowers by itself."""
    return min(CATEGORIES[c].priority.value for c in categories)


@dataclass(frozen=True)
class GroupKey:
    subject_account_id: object
    subject_kind: CaseSubject
    subject_ref: object | None
    family: str
