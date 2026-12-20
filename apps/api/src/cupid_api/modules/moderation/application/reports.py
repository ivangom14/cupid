"""Reports (ADR 0022 §2-§4, §11). A report is a communication that gets evaluated: it never votes,
never sanctions, never reveals the reporter to the reported person and never depends on how many
reports exist. Reporter ≠ reported: the 404 for unknown/foreign/old handles is uniform (safety).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.application.moderation import message_evidence
from cupid_api.modules.identity.application.facts import account_facts, account_facts_many
from cupid_api.modules.moderation.application import audit
from cupid_api.modules.moderation.application.context import OPEN_CASE_HOLD_DAYS, ModerationContext
from cupid_api.modules.moderation.application.pagination import decode, encode
from cupid_api.modules.moderation.domain import abuse
from cupid_api.modules.moderation.domain.cases import (
    case_priority,
    case_subject,
    report_status_for,
)
from cupid_api.modules.moderation.domain.categories import (
    ALL_TARGETS,
    CATEGORIES,
    CRITICAL_CATEGORIES,
    category_allows,
    parse_category,
)
from cupid_api.modules.moderation.domain.errors import invalid_category, rate_limited
from cupid_api.modules.moderation.domain.vocabulary import (
    OPEN_CASE_STATUSES,
    CaseEventKind,
    CaseStatus,
    CaseSubject,
    EvidenceKind,
    ReportCategory,
)
from cupid_api.modules.moderation.infrastructure.models import (
    CaseEventModel,
    CaseModel,
    EvidenceModel,
    ReportModel,
)
from cupid_api.modules.photos.application import moderation as photo_moderation
from cupid_api.modules.photos.application.queries import ready_photo_id_at
from cupid_api.modules.profiles.application.moderation import snapshot
from cupid_api.modules.safety.application.policy import is_blocked
from cupid_api.modules.safety.application.ports import ResolvedTarget, TargetRef
from cupid_api.modules.safety.application.targets import release_target, resolve_target
from cupid_api.modules.safety.domain.errors import target_not_found
from cupid_api.modules.safety.domain.vocabulary import InteractionContext, TargetKind

DESCRIPTION_MAX = 1000
PER_MINUTE = 5
PER_DAY = 20
CRITICAL_PER_DAY = 10
DUPLICATE_WINDOW = timedelta(hours=24)
_ZERO_UUID = uuid.UUID(int=0)
_R = ReportModel
_C = CaseModel


@dataclass(frozen=True)
class ReportReceipt:
    id: uuid.UUID
    status: str
    created_at: datetime
    created: bool  # False: replay (same operationId) or duplicate within 24 h


def clean_description(text: str | None) -> str | None:
    """Trim; drop control characters other than newline; empty ⇒ None. Length is validated by the
    schema (≤ 1000) and re-checked here for service callers."""
    if text is None:
        return None
    kept = "".join(ch for ch in text if ch in "\n\t" or ch.isprintable()).strip()
    return kept[:DESCRIPTION_MAX] or None


async def _lock_reporter(session: AsyncSession, reporter: uuid.UUID) -> None:
    await session.execute(
        sa.text("SELECT pg_advisory_xact_lock(40009, hashtext(:k))"), {"k": f"report:{reporter}"}
    )


def _receipt(row: ReportModel, created: bool) -> ReportReceipt:
    return ReportReceipt(row.id, row.status, row.created_at, created)


async def _check_limits(
    session: AsyncSession, reporter: uuid.UUID, category: ReportCategory, now: datetime
) -> None:
    last_minute = await session.scalar(
        sa.select(sa.func.count()).where(
            _R.reporter_id == reporter, _R.created_at > now - timedelta(minutes=1)
        )
    )
    if (last_minute or 0) >= PER_MINUTE:
        raise rate_limited(60)
    critical = category in CRITICAL_CATEGORIES
    crit_filter = _R.category.in_([c.value for c in CRITICAL_CATEGORIES])
    day = await session.scalar(
        sa.select(sa.func.count()).where(
            _R.reporter_id == reporter,
            _R.created_at > now - timedelta(days=1),
            crit_filter if critical else sa.not_(crit_filter),
        )
    )
    if (day or 0) >= (CRITICAL_PER_DAY if critical else PER_DAY):
        raise rate_limited(3600)


async def _signals(
    session: AsyncSession,
    reporter: uuid.UUID,
    subject: uuid.UUID,
    duplicate: bool,
    now: datetime,
) -> list[str]:
    recent = await session.scalar(
        sa.select(sa.func.count()).where(
            _R.reporter_id == reporter, _R.created_at > now - abuse.BURST_WINDOW
        )
    )
    reported_back = await session.scalar(
        sa.select(sa.func.count()).where(
            _R.reporter_id == subject,
            _R.reported_account_id == reporter,
            _R.created_at > now - abuse.RETALIATION_WINDOW,
        )
    )
    blocked_us = await is_blocked(session, subject, reporter, now, context=InteractionContext.MATCH)
    facts = await account_facts(session, reporter)
    age = (now - facts.created_at) if facts is not None and facts.created_at is not None else None
    others = (
        (
            await session.execute(
                sa.select(_R.reporter_id)
                .distinct()
                .where(
                    _R.reported_account_id == subject,
                    _R.reporter_id.is_not(None),
                    _R.created_at > now - abuse.COORDINATION_WINDOW,
                )
            )
        )
        .scalars()
        .all()
    )
    new_reporters = 0
    reporters = [o for o in others if o is not None]
    if reporters:
        for fact in (await account_facts_many(session, [*reporters, reporter])).values():
            if fact.created_at is not None and now - fact.created_at < abuse.NEW_ACCOUNT_AGE:
                new_reporters += 1
    return abuse.abuse_signals(
        abuse.AbuseInputs(
            duplicate=duplicate,
            recent_reports_by_reporter=int(recent or 0) + 1,
            subject_reported_or_blocked_reporter=bool(reported_back) or bool(blocked_us),
            reporter_account_age=age,
            new_reporters_on_subject=new_reporters,
        )
    )


async def _resolve_photo(
    session: AsyncSession, resolved: ResolvedTarget, ref: TargetRef
) -> uuid.UUID:
    """The photo the reporter could see at that position (public visibility), or the 404."""
    if ref.position is None:
        raise target_not_found()
    photo_id = await ready_photo_id_at(session, resolved.account_id, ref.position)
    if photo_id is None:
        raise target_not_found()
    return photo_id


async def _find_or_create_case(
    session: AsyncSession,
    *,
    subject: uuid.UUID,
    kind: CaseSubject,
    resource: uuid.UUID | None,
    category: ReportCategory,
    synthetic: bool,
    now: datetime,
) -> tuple[uuid.UUID, bool]:
    info = CATEGORIES[category]
    for _ in range(4):
        inserted = await session.scalar(
            pg_insert(_C)
            .values(
                subject_account_id=subject,
                subject_kind=kind.value,
                subject_ref=resource,
                category=category.value,
                family=info.family,
                priority=info.priority.value,
                status=CaseStatus.OPEN.value,
                restricted=info.restricted,
                report_count=0,
                synthetic=synthetic,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_nothing()
            .returning(_C.id)
        )
        if inserted is not None:
            return inserted, True
        existing = await session.scalar(
            sa.select(_C.id).where(
                _C.subject_account_id == subject,
                _C.subject_kind == kind.value,
                sa.func.coalesce(_C.subject_ref, _ZERO_UUID) == (resource or _ZERO_UUID),
                _C.family == info.family,
                _C.status.in_([s.value for s in OPEN_CASE_STATUSES]),
            )
        )
        if existing is not None:
            return existing, False
    raise RuntimeError("could not group the report into a case")  # pragma: no cover


async def create_report(
    session: AsyncSession,
    ctx: ModerationContext,
    reporter: uuid.UUID,
    ref: TargetRef,
    category_raw: str,
    description: str | None,
    operation_id: uuid.UUID,
    now: datetime,
    *,
    synthetic: bool = False,
) -> ReportReceipt:
    """File a report (does not commit). Idempotent by `operation_id`; a duplicate of the same
    person/object/category within 24 h answers the existing receipt."""
    if ref.kind not in ALL_TARGETS:  # reserved kinds (message, conversation): uniform 404
        raise target_not_found()
    category = parse_category(category_raw)
    if category is None or not category_allows(category, ref.kind):
        raise invalid_category()
    description = clean_description(description)

    await _lock_reporter(session, reporter)
    replay = await session.scalar(
        sa.select(_R).where(_R.reporter_id == reporter, _R.operation_id == operation_id)
    )
    if replay is not None:
        return _receipt(replay, False)
    await _check_limits(session, reporter, category, now)

    resolved = await resolve_target(session, ctx.safety, reporter, ref, now)
    subject = resolved.account_id
    photo_id: uuid.UUID | None = None
    if ref.kind == TargetKind.PHOTO:
        photo_id = await _resolve_photo(session, resolved, ref)

    duplicate = await session.scalar(
        sa.select(_R).where(
            _R.reporter_id == reporter,
            _R.reported_account_id == subject,
            _R.category == category.value,
            sa.func.coalesce(_R.resource_ref, _ZERO_UUID) == (photo_id or _ZERO_UUID),
            _R.created_at > now - DUPLICATE_WINDOW,
        )
    )
    if duplicate is not None:
        return _receipt(duplicate, False)

    signals = await _signals(session, reporter, subject, False, now)
    subject_kind = case_subject(ref.kind)
    case_id, created_case = await _find_or_create_case(
        session,
        subject=subject,
        kind=subject_kind,
        resource=photo_id,
        category=category,
        synthetic=synthetic,
        now=now,
    )
    info = CATEGORIES[category]
    row = _R(
        reporter_id=reporter,
        reported_account_id=subject,
        operation_id=operation_id,
        target_kind=ref.kind.value,
        target_ref=resolved.interaction_id,
        target_detail=_detail(ref),
        resource_ref=photo_id,
        category=category.value,
        description=description,
        priority=info.priority.value,
        case_id=case_id,
        abuse_signals=signals,
        synthetic=synthetic,
        created_at=now,
    )
    session.add(row)
    # Attach to the case: counters, the most serious priority (never lowers) and restriction.
    await session.execute(
        sa.update(_C)
        .where(_C.id == case_id)
        .values(
            report_count=_C.report_count + 1,
            priority=sa.func.least(_C.priority, case_priority([category])),
            restricted=_C.restricted | info.restricted,
            updated_at=now,
        )
    )
    case_status = await session.scalar(sa.select(_C.status).where(_C.id == case_id))
    row.status = report_status_for(CaseStatus(case_status or "open")).value
    await session.flush()
    session.add(
        CaseEventModel(
            case_id=case_id,
            kind=(CaseEventKind.CREATED if created_case else CaseEventKind.REPORT_ATTACHED).value,
            detail={"reportId": str(row.id), "category": category.value},
            occurred_at=now,
        )
    )
    await _capture_evidence(session, case_id, row, resolved, ref, subject, photo_id, now)
    if resolved.kind == TargetKind.ASSIGNMENT_MEMBER:
        # Safety exit: leaves the pair WITHOUT any vote (never a general «skip»).
        await release_target(session, ctx.safety, reporter, ref, now)
    # Audit LAST (its advisory lock is held until commit). The reporter is NOT recorded.
    await audit.append(
        session,
        now=now,
        action="report.created",
        resource_kind="report",
        resource_id=row.id,
        actor_kind="system",
        case_id=case_id,
        reason=category.value,
        after={"priority": info.priority.value, "signals": signals},
    )
    return _receipt(row, True)


def _detail(ref: TargetRef) -> str | None:
    parts = []
    if ref.side:
        parts.append(f"side={ref.side}")
    if ref.via:
        parts.append(f"via={ref.via.value}")
    if ref.position is not None:
        parts.append(f"position={ref.position}")
    return ",".join(parts) or None


async def _capture_evidence(
    session: AsyncSession,
    case_id: uuid.UUID,
    report: ReportModel,
    resolved: ResolvedTarget,
    ref: TargetRef,
    subject: uuid.UUID,
    photo_id: uuid.UUID | None,
    now: datetime,
) -> None:
    """Minimal evidence (ADR 0022 §6): a text snapshot (once per profile version), a reference to
    the interaction and, for photos, a reference + a hold on the ORIGINAL (never a copy)."""
    snap = await snapshot(session, subject)
    if snap is not None:
        version = snap["profileVersion"]
        known = await session.scalar(
            sa.select(sa.func.count()).where(
                EvidenceModel.case_id == case_id,
                EvidenceModel.kind == EvidenceKind.PROFILE_SNAPSHOT.value,
                EvidenceModel.content["profileVersion"].astext == str(version),
            )
        )
        if not known:
            session.add(
                EvidenceModel(
                    case_id=case_id,
                    report_id=report.id,
                    kind=EvidenceKind.PROFILE_SNAPSHOT.value,
                    content=snap,
                    captured_at=now,
                    retention_until=None,
                )
            )
    content: dict[str, Any] = {
        "interaction": resolved.kind.value,
        "interactionId": str(resolved.interaction_id),
        "live": resolved.live,
    }
    if ref.side:
        content["side"] = ref.side
    session.add(
        EvidenceModel(
            case_id=case_id,
            report_id=report.id,
            kind=EvidenceKind.INTERACTION_REFERENCE.value,
            content=content,
            captured_at=now,
        )
    )
    if ref.kind == TargetKind.MESSAGE:
        # Phase 9: ONLY the reported message (never the history), sensitive, moderation retention.
        message = await message_evidence(session, report.reporter_id or _ZERO_UUID, ref.id)
        if message is not None:
            session.add(
                EvidenceModel(
                    case_id=case_id,
                    report_id=report.id,
                    kind=EvidenceKind.MESSAGE_SNAPSHOT.value,
                    content=message,
                    sensitive=True,
                    captured_at=now,
                )
            )
    if photo_id is not None:
        session.add(
            EvidenceModel(
                case_id=case_id,
                report_id=report.id,
                kind=EvidenceKind.PHOTO_REFERENCE.value,
                photo_id=photo_id,
                content={"position": ref.position},
                sensitive=True,
                captured_at=now,
            )
        )
        await photo_moderation.place_hold(
            session, photo_id, now + timedelta(days=OPEN_CASE_HOLD_DAYS)
        )


# ---------------------------------------------------------------- the reporter's own list
@dataclass(frozen=True)
class MyReport:
    id: uuid.UUID
    category: str
    target_kind: str
    status: str
    created_at: datetime


async def my_reports(
    session: AsyncSession, reporter: uuid.UUID, cursor: str | None, limit: int
) -> tuple[list[MyReport], str | None]:
    """The reporter's own reports, newest first. Only generic status: never the outcome."""
    limit = max(1, min(limit, 50))
    stmt = (
        sa.select(_R.id, _R.category, _R.target_kind, _R.status, _R.created_at)
        .where(_R.reporter_id == reporter)
        .order_by(_R.created_at.desc(), _R.id.desc())
        .limit(limit + 1)
    )
    decoded = decode(cursor, 2)
    if decoded is not None:
        try:
            at = datetime.fromisoformat(decoded[0])
            last = uuid.UUID(decoded[1])
        except ValueError:
            at = None
        else:
            stmt = stmt.where(sa.tuple_(_R.created_at, _R.id) < sa.tuple_(at, last))
    rows = (await session.execute(stmt)).all()
    items = [MyReport(*r) for r in rows[:limit]]
    nxt = (
        encode([items[-1].created_at.isoformat(), str(items[-1].id)]) if len(rows) > limit else None
    )
    return items, nxt
