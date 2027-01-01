"""Retention and reconciliation (ADR 0022 §6, §10). Idempotent; counts only."""

import logging
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.db import set_local_timeouts
from cupid_api.core.jobs import single_runner
from cupid_api.modules.moderation.application import audit
from cupid_api.modules.moderation.application.actions import reconcile_actions
from cupid_api.modules.moderation.application.context import AUDIT_RETENTION_DAYS
from cupid_api.modules.moderation.infrastructure.models import (
    ActionModel,
    CaseModel,
    CaseNoteModel,
    EvidenceModel,
    ReportModel,
)
from cupid_api.modules.photos.application import moderation as photo_moderation

logger = logging.getLogger("cupid_api.moderation.retention")

_EVIDENCE_LOCK_KEY = 2
_AUDIT_LOCK_KEY = 3
_STATEMENT_TIMEOUT_MS = 300_000


async def purge_evidence(
    session: AsyncSession, now: datetime, *, limit: int = 500
) -> dict[str, int]:
    """Wipe evidence, notes and report descriptions of cases past their retention, and release
    the photo holds that no other evidence needs. Case rows and measures remain as a minimal
    history (ids and codes)."""
    due = (
        (
            await session.execute(
                sa.select(EvidenceModel)
                .where(EvidenceModel.purged_at.is_(None), EvidenceModel.retention_until <= now)
                .order_by(EvidenceModel.retention_until)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        .scalars()
        .all()
    )
    photo_ids = {e.photo_id for e in due if e.photo_id is not None}
    case_ids = {e.case_id for e in due}
    for e in due:
        e.content = {}
        e.purged_at = now
    await session.flush()
    released = 0
    for photo_id in photo_ids:
        still_needed = await session.scalar(
            sa.select(sa.func.count()).where(
                EvidenceModel.photo_id == photo_id, EvidenceModel.purged_at.is_(None)
            )
        )
        if not still_needed:
            released += await photo_moderation.release_holds(session, [photo_id])
    notes = 0
    reports = 0
    if case_ids:
        notes = (
            await session.execute(
                sa.delete(CaseNoteModel).where(CaseNoteModel.case_id.in_(case_ids))
            )
        ).rowcount  # type: ignore[attr-defined]
        reports = (
            await session.execute(
                sa.update(ReportModel)
                .where(ReportModel.case_id.in_(case_ids), ReportModel.description.is_not(None))
                .values(description=None)
            )
        ).rowcount  # type: ignore[attr-defined]
        # Internal justifications are free text about people: same retention as notes.
        await session.execute(
            sa.update(ActionModel)
            .where(ActionModel.case_id.in_(case_ids), ActionModel.justification.is_not(None))
            .values(justification=None)
        )
        await session.execute(
            sa.update(CaseModel)
            .where(CaseModel.id.in_(case_ids))
            .values(resolution_justification=None)
        )
    return {
        "evidencePurged": len(due),
        "photoHoldsReleased": released,
        "notesDeleted": int(notes),
        "descriptionsCleared": int(reports),
    }


async def purge_audit(session: AsyncSession, now: datetime) -> dict[str, int]:
    removed = await audit.purge_expired(session, now - timedelta(days=AUDIT_RETENTION_DAYS))
    return {"auditPurged": removed}


async def run_retention(
    sessionmaker: async_sessionmaker[AsyncSession], now: datetime
) -> dict[str, int]:
    """Scheduled purge (A-01): one transaction per step, single runner per step. A failing step
    does not stop the other; the first failure is re-raised at the end so the job records it."""
    counts: dict[str, int] = {}
    failure: Exception | None = None
    for key, step in ((_EVIDENCE_LOCK_KEY, purge_evidence), (_AUDIT_LOCK_KEY, purge_audit)):
        try:
            async with single_runner(sessionmaker, key) as session:
                if session is None:
                    continue
                await set_local_timeouts(session, statement_ms=_STATEMENT_TIMEOUT_MS)
                result = await step(session, now)
                await session.commit()
                counts.update(result)
        except Exception as exc:
            logger.error(
                "moderation retention step failed",
                extra={"step": step.__name__, "error_type": type(exc).__name__},
            )
            failure = failure or exc
    if failure is not None:
        raise failure
    return counts


async def reconcile(session: AsyncSession, now: datetime) -> dict[str, Any]:
    """Bookkeeping of measures whose restriction ended by time (`safety.cli reconcile` re-runs
    the effect listeners; this keeps the measure records tidy)."""
    return {"actionsExpired": await reconcile_actions(session, now)}
