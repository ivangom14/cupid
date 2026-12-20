"""Measures as the person sees them, and appeals (ADR 0022 §8).

The person sees the kind of measure, the reason by category, dates, state and outcome: never who
reported, how many people, their words or the internal notes. Appealing does NOT suspend the
measure; an upheld appeal revokes it (restrictions end; removed content and ended matches are not
restored)."""

import contextlib
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.moderation.application import audit, grants
from cupid_api.modules.moderation.application.actions import effective_status, revoke_action
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.application.cases import _event
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.application.pagination import decode, encode
from cupid_api.modules.moderation.domain import actions as rules
from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.domain.errors import (
    appeal_exists,
    appeal_not_found,
    appeal_resolved,
    invalid_action,
    measure_not_applicable,
    measure_not_found,
    reviewer_conflict,
)
from cupid_api.modules.moderation.domain.vocabulary import (
    ActionKind,
    ActionStatus,
    AppealStatus,
    CaseEventKind,
)
from cupid_api.modules.moderation.infrastructure.models import ActionModel, AppealModel
from cupid_api.modules.photos.application import moderation as photo_moderation
from cupid_api.modules.profiles.application import moderation as profile_moderation

_A = ActionModel
_P = AppealModel
STATEMENT_MAX = 1000


@dataclass(frozen=True)
class MeasureView:
    action: ActionModel
    status: str
    appealable: bool
    appeal: AppealModel | None
    notice: str


def _appealable(row: ActionModel, status: str, has_appeal: bool, now: datetime) -> bool:
    if has_appeal or row.kind == ActionKind.NO_VIOLATION.value:
        return False
    if status == ActionStatus.ACTIVE.value:
        return True
    return (
        status == ActionStatus.COMPLETED.value
        and now - row.created_at <= rules.APPEAL_WINDOW_ONE_SHOT
    )


async def my_measures(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> tuple[list[MeasureView], list[profile_moderation.FieldNotice], list[tuple[uuid.UUID, str]]]:
    """Own measures (newest first), removed-field notices and own photos hidden by moderation."""
    rows = (
        (
            await session.execute(
                sa.select(_A)
                .where(_A.account_id == account_id, _A.kind != ActionKind.NO_VIOLATION.value)
                .order_by(_A.created_at.desc(), _A.id.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    appeals = {
        a.action_id: a
        for a in (
            await session.execute(
                sa.select(_P).where(_P.action_id.in_([r.id for r in rows] or [uuid.UUID(int=0)]))
            )
        )
        .scalars()
        .all()
    }
    views = []
    for row in rows:
        status = effective_status(row, now)
        appeal = appeals.get(row.id)
        views.append(
            MeasureView(
                row,
                status,
                _appealable(row, status, appeal is not None, now),
                appeal,
                rules.NOTICE_TEXT[ActionKind(row.kind)],
            )
        )
    notices = await profile_moderation.open_notices(session, account_id)
    photos = [(p, s) for p, s, _ in await photo_moderation.owner_notices(session, account_id)]
    return views, notices, photos


async def submit_appeal(
    session: AsyncSession,
    account_id: uuid.UUID,
    action_id: uuid.UUID,
    statement: str | None,
    operation_id: uuid.UUID,
    now: datetime,
) -> tuple[AppealModel, bool]:
    """(appeal, created). Replays of the same `operation_id` answer the stored appeal (200)."""
    row = await session.get(_A, action_id)
    if row is None or row.account_id != account_id or row.kind == ActionKind.NO_VIOLATION.value:
        raise measure_not_found()
    existing = await session.scalar(sa.select(_P).where(_P.action_id == action_id))
    if existing is not None:
        if existing.operation_id == operation_id:
            return existing, False
        raise appeal_exists()
    status = effective_status(row, now)
    if not _appealable(row, status, False, now):
        raise measure_not_applicable()
    text = (statement or "").strip() or None
    if text is not None and len(text) > STATEMENT_MAX:
        raise invalid_action("Statement too long.")
    appeal = _P(
        action_id=action_id,
        account_id=account_id,
        operation_id=operation_id,
        status=AppealStatus.PENDING.value,
        statement=text,
        created_at=now,
    )
    try:
        async with session.begin_nested():
            session.add(appeal)
            await session.flush()
    except IntegrityError:
        existing = await session.scalar(sa.select(_P).where(_P.action_id == action_id))
        if existing is not None and existing.operation_id == operation_id:
            return existing, False
        raise appeal_exists() from None
    if row.case_id is not None:
        await _event(
            session,
            row.case_id,
            CaseEventKind.APPEAL_SUBMITTED,
            now,
            detail={"appealId": str(appeal.id)},
        )
    await audit.append(
        session,
        now=now,
        action="appeal.submitted",
        resource_kind="appeal",
        resource_id=appeal.id,
        actor_kind="system",
        case_id=row.case_id,
        reason=row.kind,
    )
    return appeal, True


# ---------------------------------------------------------------- administration
async def list_appeals(
    session: AsyncSession, actor: AdminActor, status: str | None, cursor: str | None, limit: int
) -> tuple[list[tuple[AppealModel, ActionModel]], str | None]:
    actor.require(perm.APPEAL_REVIEW)
    limit = max(1, min(limit, 50))
    stmt = (
        sa.select(_P, _A)
        .join(_A, _A.id == _P.action_id)
        .where(sa.or_(_P.account_id.is_(None), _P.account_id != actor.account_id))
    )
    if status == "open" or status is None:
        stmt = stmt.where(_P.status.in_(("pending", "in_review")))
    else:
        stmt = stmt.where(_P.status == status)
    decoded = decode(cursor, 2)
    if decoded is not None:
        with contextlib.suppress(ValueError, TypeError):
            stmt = stmt.where(
                sa.tuple_(_P.created_at, _P.id)
                > sa.tuple_(datetime.fromisoformat(decoded[0]), uuid.UUID(decoded[1]))
            )
    rows = (await session.execute(stmt.order_by(_P.created_at, _P.id).limit(limit + 1))).all()
    items = [(r[0], r[1]) for r in rows[:limit]]
    nxt = None
    if len(rows) > limit:
        nxt = encode([items[-1][0].created_at.isoformat(), str(items[-1][0].id)])
    return items, nxt


async def appeal_detail(
    session: AsyncSession, actor: AdminActor, appeal_id: uuid.UUID, now: datetime
) -> tuple[AppealModel, ActionModel]:
    actor.require(perm.APPEAL_REVIEW)
    appeal = await session.get(_P, appeal_id)
    action = await session.get(_A, appeal.action_id) if appeal is not None else None
    if appeal is None or action is None or appeal.account_id == actor.account_id:
        raise appeal_not_found()
    await audit.append(
        session,
        now=now,
        action="appeal.viewed",
        resource_kind="appeal",
        resource_id=appeal.id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=action.case_id,
        correlation_id=actor.request_id,
    )
    return appeal, action


async def resolve_appeal(
    session: AsyncSession,
    ctx: ModerationContext,
    actor: AdminActor,
    appeal_id: uuid.UUID,
    outcome: str,
    note: str | None,
    now: datetime,
) -> AppealModel:
    """`upheld` revokes the measure; `rejected` keeps it. A supervisor other than the one who
    applied the measure reviews it; when there is no other supervisor the same person may, and the
    audit records `same_reviewer`."""
    actor.require(perm.APPEAL_REVIEW)
    if outcome not in (AppealStatus.UPHELD.value, AppealStatus.REJECTED.value):
        raise invalid_action("Unknown outcome.")
    head = await session.get(_P, appeal_id)
    if head is None:
        raise appeal_not_found()
    action = await session.get(_A, head.action_id)
    if action is None or action.account_id is None:
        raise appeal_not_found()
    appeal = await session.get(_P, appeal_id, with_for_update=True)
    assert appeal is not None  # noqa: S101
    if appeal.status in (
        AppealStatus.UPHELD.value,
        AppealStatus.REJECTED.value,
        AppealStatus.CLOSED.value,
    ):
        raise appeal_resolved()
    if action.account_id == actor.account_id:
        raise reviewer_conflict()  # never one's own measure, even as the only supervisor (D-02)
    same = action.applied_by == actor.account_id
    if same and await grants.other_supervisors(session, actor.account_id) > 0:
        raise reviewer_conflict()
    cleaned = (note or "").strip()[:1000] or None
    if outcome == AppealStatus.UPHELD.value and action.status != ActionStatus.REVOKED.value:
        await revoke_action(
            session, ctx, actor, action.id, "appeal_upheld", now, appeal_upheld=True
        )
    appeal.status = outcome
    appeal.reviewer_id = actor.account_id
    appeal.resolution_code = outcome
    appeal.resolution_note = cleaned
    appeal.reviewed_at = now
    appeal.resolved_at = now
    appeal.version += 1
    if action.case_id is not None:
        await _event(
            session,
            action.case_id,
            CaseEventKind.APPEAL_RESOLVED,
            now,
            actor_id=actor.account_id,
            detail={"appealId": str(appeal.id), "outcome": outcome},
        )
    await session.flush()
    after: dict[str, Any] = {"outcome": outcome}
    if same:
        after["same_reviewer"] = True
    await audit.append(
        session,
        now=now,
        action="appeal.resolved",
        resource_kind="appeal",
        resource_id=appeal.id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        case_id=action.case_id,
        before={"status": head.status},
        after=after,
        correlation_id=actor.request_id,
    )
    return appeal


async def close_open_appeals(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> int:
    """Account deleted: pending appeals are closed (nobody is left to answer)."""
    result = await session.execute(
        sa.update(_P)
        .where(_P.account_id == account_id, _P.status.in_(("pending", "in_review")))
        .values(
            status=AppealStatus.CLOSED.value,
            resolution_code="subject_deleted",
            resolved_at=now,
        )
    )
    return int(result.rowcount)  # type: ignore[attr-defined]
