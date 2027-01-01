"""Cases: queue, detail, assignment, transitions and notes (ADR 0022 §4-§5). Every mutation is
validated in the server with the optimistic `version`; the client never sets arbitrary states."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from cupid_api.modules.identity.application.facts import account_facts
from cupid_api.modules.moderation.application import audit, grants, withholding
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.application.context import (
    EVIDENCE_RETENTION_DAYS,
    NOTE_MAX,
    ModerationContext,
)
from cupid_api.modules.moderation.application.pagination import decode, encode
from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.domain.cases import (
    RESOLVED,
    decision_allows,
    report_status_for,
    transition_permission,
)
from cupid_api.modules.moderation.domain.errors import (
    case_not_found,
    decision_required,
    invalid_justification,
    invalid_transition,
    version_conflict,
)
from cupid_api.modules.moderation.domain.justification import clean_justification
from cupid_api.modules.moderation.domain.service_levels import (
    FIRST_REVIEW_TARGETS,
    SLA_POLICY_VERSION,
)
from cupid_api.modules.moderation.domain.vocabulary import (
    OPEN_CASE_STATUSES,
    CaseEventKind,
    CaseStatus,
    Priority,
)
from cupid_api.modules.moderation.infrastructure.models import (
    ActionModel,
    AppealModel,
    CaseEventModel,
    CaseModel,
    CaseNoteModel,
    EvidenceModel,
    ReportModel,
)
from cupid_api.modules.photos.application import moderation as photo_moderation
from cupid_api.modules.profiles.application.moderation import snapshot
from cupid_api.modules.safety.application.restrictions import restrictions_of

_C = CaseModel
_OPEN = [s.value for s in OPEN_CASE_STATUSES]


# ---------------------------------------------------------------- loading and authorisation
async def load_case(
    session: AsyncSession, actor: AdminActor, case_id: uuid.UUID, *, lock: bool = False
) -> CaseModel:
    """The case, or the uniform 404 (unknown, or restricted and the actor lacks the permission)."""
    stmt = sa.select(_C).where(_C.id == case_id)
    if lock:
        stmt = stmt.with_for_update()
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None or (row.restricted and not actor.has(perm.CASE_READ_RESTRICTED)):
        raise case_not_found()
    if await _conflicted(session, actor, row):
        raise case_not_found()  # conflict of interest: same uniform 404 (D-01)
    return row


async def _conflicted(session: AsyncSession, actor: AdminActor, row: CaseModel) -> bool:
    """A staff member never reads or handles a case about themself or one they reported."""
    if row.subject_account_id == actor.account_id:
        return True
    reported = await session.scalar(
        sa.select(sa.literal(True))
        .where(ReportModel.case_id == row.id, ReportModel.reporter_id == actor.account_id)
        .limit(1)
    )
    return bool(reported)


def _not_conflicted(actor: AdminActor) -> sa.ColumnElement[bool]:
    """SQL twin of `_conflicted` for queue listings."""
    mine = aliased(ReportModel)  # own alias: callers may already select from the reports
    own_report = (
        sa.select(sa.literal(1))
        .where(mine.case_id == _C.id, mine.reporter_id == actor.account_id)
        .exists()
    )
    return sa.and_(
        sa.or_(_C.subject_account_id.is_(None), _C.subject_account_id != actor.account_id),
        ~own_report,
    )


def case_visibility(actor: AdminActor) -> list[sa.ColumnElement[bool]]:
    """WHERE clauses of the cases this actor may see (conflict of interest and restricted)."""
    clauses = [_not_conflicted(actor)]
    if not actor.has(perm.CASE_READ_RESTRICTED):
        clauses.append(_C.restricted.is_(False))
    return clauses


def audit_case_visible(
    actor: AdminActor, case_id: sa.orm.InstrumentedAttribute[uuid.UUID | None]
) -> sa.ColumnElement[bool]:
    """Phase 13 (B-08): audit entries tied to a case follow the case's own visibility: never a
    case the actor is the subject or a reporter of, never a restricted case without
    `case.read_restricted`. Entries without a case stay visible to audit readers."""
    visible = sa.select(_C.id).where(_not_conflicted(actor))
    if not actor.has(perm.CASE_READ_RESTRICTED):
        visible = visible.where(_C.restricted.is_(False))
    return sa.or_(case_id.is_(None), case_id.in_(visible))


def _check_version(row: CaseModel, expected: int) -> None:
    if row.version != expected:
        raise version_conflict(row.version)


async def _event(
    session: AsyncSession,
    case_id: uuid.UUID,
    kind: CaseEventKind,
    now: datetime,
    *,
    actor_id: uuid.UUID | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    session.add(
        CaseEventModel(
            case_id=case_id,
            kind=kind.value,
            actor_id=actor_id,
            from_status=from_status,
            to_status=to_status,
            detail=detail or {},
            occurred_at=now,
        )
    )


async def sync_report_status(session: AsyncSession, case_id: uuid.UUID, status: CaseStatus) -> None:
    await session.execute(
        sa.update(ReportModel)
        .where(ReportModel.case_id == case_id)
        .values(status=report_status_for(status).value)
    )


# ---------------------------------------------------------------- queue
@dataclass(frozen=True)
class CaseFilters:
    status: str | None = None
    priority: int | None = None
    category: str | None = None
    assignee: str | None = None  # "me" | "none" | account id
    restricted: bool | None = None
    include_synthetic: bool = True
    overdue: bool = False


def _overdue_condition(priority: Priority, now: datetime) -> sa.ColumnElement[bool]:
    """SQL twin of `service_level(...).overdue` for one priority."""
    return sa.and_(
        _C.priority == priority.value,
        _C.status.in_(_OPEN),
        _C.first_reviewed_at.is_(None),
        _C.created_at < now - FIRST_REVIEW_TARGETS[priority],
    )


async def list_cases(
    session: AsyncSession,
    actor: AdminActor,
    filters: CaseFilters,
    cursor: str | None,
    limit: int,
    now: datetime,
) -> tuple[list[CaseModel], str | None]:
    """Queue ordered by (priority, age): most serious and oldest first."""
    limit = max(1, min(limit, 50))
    stmt = sa.select(_C).where(_not_conflicted(actor))
    if not actor.has(perm.CASE_READ_RESTRICTED):
        stmt = stmt.where(_C.restricted.is_(False))
    elif filters.restricted is not None:
        stmt = stmt.where(_C.restricted.is_(filters.restricted))
    if filters.status == "open_queue":
        stmt = stmt.where(_C.status.in_(_OPEN))
    elif filters.status:
        stmt = stmt.where(_C.status == filters.status)
    if filters.priority is not None:
        stmt = stmt.where(_C.priority == filters.priority)
    if filters.category:
        stmt = stmt.where(_C.category == filters.category)
    if filters.assignee == "me":
        stmt = stmt.where(_C.assignee_id == actor.account_id)
    elif filters.assignee == "none":
        stmt = stmt.where(_C.assignee_id.is_(None))
    elif filters.assignee:
        try:
            stmt = stmt.where(_C.assignee_id == uuid.UUID(filters.assignee))
        except ValueError:
            return [], None
    if filters.overdue:
        stmt = stmt.where(sa.or_(*(_overdue_condition(p, now) for p in Priority)))
    if not filters.include_synthetic:
        stmt = stmt.where(_C.synthetic.is_(False))
    decoded = decode(cursor, 3)
    if decoded is not None:
        try:
            key = sa.tuple_(_C.priority, _C.created_at, _C.id) > sa.tuple_(
                int(decoded[0]), datetime.fromisoformat(decoded[1]), uuid.UUID(decoded[2])
            )
        except (ValueError, TypeError):
            pass
        else:
            stmt = stmt.where(key)
    rows = list(
        (await session.execute(stmt.order_by(_C.priority, _C.created_at, _C.id).limit(limit + 1)))
        .scalars()
        .all()
    )
    nxt = None
    if len(rows) > limit:
        last = rows[limit - 1]
        nxt = encode([last.priority, last.created_at.isoformat(), str(last.id)])
    return rows[:limit], nxt


async def overview(session: AsyncSession, actor: AdminActor, now: datetime) -> dict[str, Any]:
    """Queue counters for the panel home (counts only)."""
    base = sa.select(_C.status, _C.priority, sa.func.count()).group_by(_C.status, _C.priority)
    if not actor.has(perm.CASE_READ_RESTRICTED):
        base = base.where(_C.restricted.is_(False))
    rows = (await session.execute(base)).all()
    by_status: dict[str, int] = {}
    open_by_priority: dict[str, int] = {}
    for status, priority, count in rows:
        by_status[status] = by_status.get(status, 0) + count
        if status in _OPEN:
            open_by_priority[str(priority)] = open_by_priority.get(str(priority), 0) + count
    unassigned = await session.scalar(
        sa.select(sa.func.count()).where(
            _C.status.in_(_OPEN),
            _C.assignee_id.is_(None),
            *([] if actor.has(perm.CASE_READ_RESTRICTED) else [_C.restricted.is_(False)]),
        )
    )
    mine = await session.scalar(
        sa.select(sa.func.count()).where(_C.status.in_(_OPEN), _C.assignee_id == actor.account_id)
    )
    pending_appeals = await session.scalar(
        sa.select(sa.func.count()).where(AppealModel.status.in_(("pending", "in_review")))
    )
    photos = await photo_moderation.count_review_queue(session)
    overdue: dict[str, int] = {}
    visible = case_visibility(actor)  # same visibility as the filtered queue
    for level in Priority:
        late = await session.scalar(
            sa.select(sa.func.count()).where(_overdue_condition(level, now), *visible)
        )
        if late:
            overdue[str(level.value)] = int(late)
    return {
        "casesByStatus": by_status,
        "openByPriority": open_by_priority,
        "unassigned": int(unassigned or 0),
        "assignedToMe": int(mine or 0),
        "pendingAppeals": int(pending_appeals or 0),
        "photosToReview": photos,
        "overdueByPriority": overdue,
        "slaPolicyVersion": SLA_POLICY_VERSION,
    }


# ---------------------------------------------------------------- detail
@dataclass
class CaseDetail:
    case: CaseModel
    reports: list[tuple[ReportModel, str]] = field(default_factory=list)  # (row, pseudonym)
    evidence: list[EvidenceModel] = field(default_factory=list)
    events: list[CaseEventModel] = field(default_factory=list)
    notes: list[CaseNoteModel] = field(default_factory=list)
    actions: list[ActionModel] = field(default_factory=list)
    appeals: list[AppealModel] = field(default_factory=list)
    subject: dict[str, Any] | None = None
    subject_status: str | None = None
    active_restrictions: list[str] = field(default_factory=list)
    content_withheld: bool = False
    withheld_evidence: set[uuid.UUID] = field(default_factory=set)


async def case_detail(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    case_id: uuid.UUID,
    now: datetime,
) -> CaseDetail:
    """Full case for a moderator. Reporters appear only as «Denunciante n»: never their ids."""
    case = await load_case(session, actor, case_id)
    detail = CaseDetail(case=case)
    reports = (
        (
            await session.execute(
                sa.select(ReportModel)
                .where(ReportModel.case_id == case_id)
                .order_by(ReportModel.created_at, ReportModel.id)
            )
        )
        .scalars()
        .all()
    )
    names: dict[uuid.UUID, str] = {}
    for index, report in enumerate(reports, start=1):
        if report.reporter_id is None:
            label = f"Denunciante {index} (cuenta eliminada)"
        else:
            if report.reporter_id not in names:
                names[report.reporter_id] = f"Denunciante {len(names) + 1}"
            label = names[report.reporter_id]
        detail.reports.append((report, label))
    detail.evidence = list(
        (
            await session.execute(
                sa.select(EvidenceModel)
                .where(EvidenceModel.case_id == case_id)
                .order_by(EvidenceModel.captured_at, EvidenceModel.id)
            )
        )
        .scalars()
        .all()
    )
    detail.content_withheld = await withholding.case_withheld(session, case_id)
    for item in detail.evidence:
        if await withholding.evidence_withheld(session, item):
            detail.withheld_evidence.add(item.id)
    detail.events = list(
        (
            await session.execute(
                sa.select(CaseEventModel)
                .where(CaseEventModel.case_id == case_id)
                .order_by(CaseEventModel.id)
            )
        )
        .scalars()
        .all()
    )
    detail.notes = list(
        (
            await session.execute(
                sa.select(CaseNoteModel)
                .where(CaseNoteModel.case_id == case_id)
                .order_by(CaseNoteModel.created_at)
            )
        )
        .scalars()
        .all()
    )
    detail.actions = list(
        (
            await session.execute(
                sa.select(ActionModel)
                .where(ActionModel.case_id == case_id)
                .order_by(ActionModel.created_at)
            )
        )
        .scalars()
        .all()
    )
    action_ids = [a.id for a in detail.actions]
    if action_ids:
        detail.appeals = list(
            (
                await session.execute(
                    sa.select(AppealModel).where(AppealModel.action_id.in_(action_ids))
                )
            )
            .scalars()
            .all()
        )
    if case.subject_account_id is not None:
        facts = await account_facts(session, case.subject_account_id)
        detail.subject_status = facts.status.value if facts is not None else None
        if facts is not None and facts.active:
            detail.subject = await snapshot(session, case.subject_account_id)
        detail.active_restrictions = [
            r.kind for r in await restrictions_of(session, case.subject_account_id, now)
        ]
    await audit.append(
        session,
        now=now,
        action="case.viewed",
        resource_kind="case",
        resource_id=case_id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=case_id,
        correlation_id=actor.request_id,
    )
    return detail


# ---------------------------------------------------------------- mutations
async def assign(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    case_id: uuid.UUID,
    assignee: str,
    now: datetime,
) -> CaseModel:
    """`me` takes the case (`case.assign`); another account needs `case.reassign` and must hold
    a role that can read the case. Taking an `open` case starts the review."""
    case = await load_case(session, actor, case_id, lock=True)
    if case.status not in _OPEN:
        raise invalid_transition(case.status, "assigned")
    if assignee == "me":
        actor.require(perm.CASE_ASSIGN)
        target = actor.account_id
    else:
        actor.require(perm.CASE_REASSIGN)
        try:
            target = uuid.UUID(assignee)
        except ValueError:
            raise case_not_found() from None
        target_perms = await _permissions_of(session, target)
        needed = perm.CASE_READ_RESTRICTED if case.restricted else perm.CASE_READ
        if needed not in target_perms:
            raise case_not_found()
    before = case.assignee_id
    case.assignee_id = target
    if case.status == CaseStatus.OPEN.value:
        await _enter_review(session, case, now, actor)
    case.version += 1
    case.updated_at = now
    await _event(
        session,
        case.id,
        CaseEventKind.ASSIGNED,
        now,
        actor_id=actor.account_id,
        detail={"assignee": str(target)},
    )
    await session.flush()
    await audit.append(
        session,
        now=now,
        action="case.assigned",
        resource_kind="case",
        resource_id=case.id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=case.id,
        before={"assignee": str(before) if before else None},
        after={"assignee": str(target)},
        correlation_id=actor.request_id,
    )
    return case


async def _permissions_of(session: AsyncSession, account_id: uuid.UUID) -> frozenset[str]:
    from cupid_api.modules.moderation.domain.permissions import permissions_of

    return permissions_of(await grants.roles_of(session, account_id))


async def _enter_review(
    session: AsyncSession, case: CaseModel, now: datetime, actor: AdminActor
) -> None:
    previous = case.status
    case.status = CaseStatus.IN_REVIEW.value
    if case.first_reviewed_at is None:
        case.first_reviewed_at = now
    await sync_report_status(session, case.id, CaseStatus.IN_REVIEW)
    await _event(
        session,
        case.id,
        CaseEventKind.STATUS_CHANGED,
        now,
        actor_id=actor.account_id,
        from_status=previous,
        to_status=case.status,
    )


async def transition(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    case_id: uuid.UUID,
    to: CaseStatus,
    expected_version: int,
    reason: str | None,
    now: datetime,
    *,
    resolution_justification: str | None = None,
) -> CaseModel:
    case = await load_case(session, actor, case_id, lock=True)
    _check_version(case, expected_version)
    source = CaseStatus(case.status)
    needed = transition_permission(source, to)
    if needed is None:
        raise invalid_transition(source.value, to.value)
    actor.require(needed)
    if to in RESOLVED and not decision_allows(to, case.decision):
        raise decision_required()
    justification: str | None = None
    if to in RESOLVED:
        justification = clean_justification(resolution_justification)
        if justification is None:
            raise invalid_justification()
        case.resolution_justification = justification
    case.status = to.value
    case.version += 1
    case.updated_at = now
    kind = CaseEventKind.STATUS_CHANGED
    if source in RESOLVED and to == CaseStatus.IN_REVIEW:
        kind = CaseEventKind.REOPENED
        case.resolved_at = None
        case.retention_until = None
        case.resolution_justification = None
    if to == CaseStatus.IN_REVIEW and case.first_reviewed_at is None:
        case.first_reviewed_at = now
    if to in RESOLVED:
        case.resolved_at = now
    if to == CaseStatus.CLOSED:
        case.closed_at = now
        case.retention_until = now + timedelta(days=EVIDENCE_RETENTION_DAYS)
        await session.execute(
            sa.update(EvidenceModel)
            .where(EvidenceModel.case_id == case.id)
            .values(retention_until=case.retention_until)
        )
    await sync_report_status(session, case.id, to)
    await _event(
        session,
        case.id,
        kind,
        now,
        actor_id=actor.account_id,
        from_status=source.value,
        to_status=to.value,
        detail={"reason": reason[:200]} if reason else None,
    )
    await session.flush()
    await audit.append(
        session,
        now=now,
        action="case.transitioned" if kind == CaseEventKind.STATUS_CHANGED else "case.reopened",
        resource_kind="case",
        resource_id=case.id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=case.id,
        reason=reason,
        before={"status": source.value},
        after={"status": to.value}
        | ({"justificationProvided": True} if justification is not None else {}),
        correlation_id=actor.request_id,
    )
    return case


async def add_note(
    session: AsyncSession,
    actor: AdminActor,
    case_id: uuid.UUID,
    body: str,
    now: datetime,
) -> CaseNoteModel:
    case = await load_case(session, actor, case_id)
    text = body.strip()
    if not 1 <= len(text) <= NOTE_MAX:
        from cupid_api.modules.moderation.domain.errors import invalid_action

        raise invalid_action("Note length is invalid.")
    note = CaseNoteModel(case_id=case.id, author_id=actor.account_id, body=text, created_at=now)
    session.add(note)
    await _event(session, case.id, CaseEventKind.NOTE_ADDED, now, actor_id=actor.account_id)
    await session.flush()
    await audit.append(  # the text of the note is NOT copied into the audit
        session,
        now=now,
        action="case.note_added",
        resource_kind="case",
        resource_id=case.id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=case.id,
        correlation_id=actor.request_id,
    )
    return note
