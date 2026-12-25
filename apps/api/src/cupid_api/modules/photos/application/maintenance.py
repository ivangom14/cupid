"""Coherence and housekeeping between PostgreSQL and the object store (contract §2.4).

`run_photo_maintenance` is idempotent and safe to run on several instances: one transaction holds
`pg_try_advisory_xact_lock`, the others return immediately. Order of effects, chosen so that a crash
at any point leaves only recoverable states:

1. expire reservations/uploads that never finished (rows -> `deleted`/`failed`);
2. delete files of `deleted` rows past the grace period, THEN the rows (a failed file deletion
   keeps the row, so the next run retries; a deleted row never has files left behind);
3. delete files of keys that no row references and that are older than one hour (orphans);
4. mark `ready` rows whose files are missing as `failed` (reconciliation) and recompact positions.
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import anyio
from sqlalchemy import delete, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.core.db import set_local_timeouts
from cupid_api.modules.photos.application.ports import ObjectStorage
from cupid_api.modules.photos.application.service import compact_positions
from cupid_api.modules.photos.infrastructure.models import ProfilePhotoModel as P
from cupid_api.modules.profiles.domain.catalog import PhotoVariant

logger = logging.getLogger("cupid_api.photos.maintenance")

MAINTENANCE_LOCK = (40_002, 1)
ORPHAN_MIN_AGE_SECONDS = 3600
_BATCH = 500


@dataclass
class MaintenanceReport:
    ran: bool = True
    expired_reservations: int = 0
    interrupted_uploads: int = 0
    files_purged: int = 0
    purge_pending: int = 0  # deleted rows whose files could not be removed (retry next run)
    orphans_removed: int = 0
    missing_files: int = 0
    affected_accounts: set[uuid.UUID] = field(default_factory=set, repr=False)

    def as_counts(self) -> dict[str, int | bool]:
        return {
            "ran": self.ran,
            "expiredReservations": self.expired_reservations,
            "interruptedUploads": self.interrupted_uploads,
            "filesPurged": self.files_purged,
            "purgePending": self.purge_pending,
            "orphansRemoved": self.orphans_removed,
            "missingFiles": self.missing_files,
        }


async def run_photo_maintenance(
    sessionmaker: async_sessionmaker[AsyncSession],
    storage: ObjectStorage,
    settings: Settings,
    now: datetime,
    *,
    apply: bool = True,
    grace_seconds: int | None = None,
) -> MaintenanceReport:
    """Do (`apply=True`) or just report (`apply=False`, the `check` command) the housekeeping."""
    report = MaintenanceReport()
    grace = settings.photo_delete_grace_seconds if grace_seconds is None else grace_seconds
    ttl = timedelta(seconds=settings.photo_pending_ttl_seconds)
    async with sessionmaker() as session:
        # Idle in transaction while files are scanned or deleted (A-02).
        await set_local_timeouts(session, idle_in_transaction_ms=0)
        got = await session.scalar(
            text("SELECT pg_try_advisory_xact_lock(:a, :b)"),
            {"a": MAINTENANCE_LOCK[0], "b": MAINTENANCE_LOCK[1]},
        )
        if not got:
            return MaintenanceReport(ran=False)
        await _expire(session, now, ttl, report, apply)
        await _purge(session, storage, now, grace, report, apply)
        await _orphans(session, storage, now, report, apply)
        await _reconcile(session, storage, now, report, apply)
        if apply:
            await session.commit()
        else:
            await session.rollback()
    return report


async def _expire(
    session: AsyncSession, now: datetime, ttl: timedelta, report: MaintenanceReport, apply: bool
) -> None:
    cutoff = now - ttl
    # Reservations never uploaded, and `failed` uploads nobody retried within one TTL: retire them.
    retire = select(P.id).where(
        ((P.status == "pending_upload") & (P.created_at <= cutoff))
        | ((P.status == "failed") & (P.updated_at <= cutoff))
    )
    interrupted = select(P.id).where(P.status == "processing", P.updated_at <= cutoff)
    to_retire = list((await session.scalars(retire)).all())
    to_fail = list((await session.scalars(interrupted)).all())
    report.expired_reservations = len(to_retire)
    report.interrupted_uploads = len(to_fail)
    if not apply:
        return
    if to_retire:
        await session.execute(
            update(P)
            .where(P.id.in_(to_retire), P.status.in_(("pending_upload", "failed")))
            .values(status="deleted", deleted_at=now, updated_at=now)
        )
    if to_fail:
        await session.execute(
            update(P)
            .where(P.id.in_(to_fail), P.status == "processing")
            .values(status="failed", failure_code="interrupted", updated_at=now)
        )


async def _purge(
    session: AsyncSession,
    storage: ObjectStorage,
    now: datetime,
    grace: int,
    report: MaintenanceReport,
    apply: bool,
) -> None:
    cutoff = now - timedelta(seconds=grace)
    rows = (
        await session.execute(
            select(P.id, P.storage_key).where(
                P.status == "deleted",
                P.deleted_at <= cutoff,
                # Phase 8: evidence hold (ADR 0022 §6): the ORIGINAL stays until the hold ends.
                or_(P.moderation_hold_until.is_(None), P.moderation_hold_until <= now),
            )
        )
    ).all()
    done: list[uuid.UUID] = []
    for photo_id, key in rows:
        if not apply:
            report.files_purged += 1
            continue
        try:
            await anyio.to_thread.run_sync(storage.delete, key)
        except OSError:
            report.purge_pending += 1
            logger.warning("could not delete the files of a removed photo; will retry")
            continue
        done.append(photo_id)
    report.files_purged += len(done)
    if done:
        await session.execute(delete(P).where(P.id.in_(done)))


async def _orphans(
    session: AsyncSession,
    storage: ObjectStorage,
    now: datetime,
    report: MaintenanceReport,
    apply: bool,
) -> None:
    horizon = now.timestamp() - ORPHAN_MIN_AGE_SECONDS

    def old_keys() -> list[str]:
        return [key for key, mtime in storage.iter_keys() if mtime <= horizon]

    candidates = await anyio.to_thread.run_sync(old_keys)
    for start in range(0, len(candidates), _BATCH):
        chunk = candidates[start : start + _BATCH]
        known = set(
            (await session.scalars(select(P.storage_key).where(P.storage_key.in_(chunk)))).all()
        )
        for key in chunk:
            if key in known:
                continue
            report.orphans_removed += 1
            if apply:
                try:
                    await anyio.to_thread.run_sync(storage.delete, key)
                except OSError:
                    report.orphans_removed -= 1
                    logger.warning("could not delete an orphan file set; will retry")


def _missing(
    storage: ObjectStorage, batch: list[tuple[uuid.UUID, uuid.UUID, str]]
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    return [
        (photo_id, account_id)
        for photo_id, account_id, key in batch
        if not (storage.exists(key, PhotoVariant.FULL) and storage.exists(key, PhotoVariant.THUMB))
    ]


async def _reconcile(
    session: AsyncSession,
    storage: ObjectStorage,
    now: datetime,
    report: MaintenanceReport,
    apply: bool,
) -> None:
    last: uuid.UUID | None = None
    broken: list[tuple[uuid.UUID, uuid.UUID]] = []
    while True:
        query = select(P.id, P.account_id, P.storage_key).where(P.status == "ready").order_by(P.id)
        if last is not None:
            query = query.where(P.id > last)
        rows = (await session.execute(query.limit(_BATCH))).all()
        if not rows:
            break
        last = rows[-1][0]

        broken += await anyio.to_thread.run_sync(
            _missing, storage, [(r[0], r[1], r[2]) for r in rows]
        )
    report.missing_files = len(broken)
    if not apply or not broken:
        return
    ids = [pid for pid, _ in broken]
    await session.execute(text("SET CONSTRAINTS uq_profile_photos_position DEFERRED"))
    await session.execute(
        update(P)
        .where(P.id.in_(ids), P.status == "ready")
        .values(status="failed", position=None, failure_code="missing_file", updated_at=now)
    )
    for account_id in {acct for _, acct in broken}:
        await compact_positions(session, account_id)
