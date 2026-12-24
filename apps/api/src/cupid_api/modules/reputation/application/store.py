"""Small writes shared by the reputation use cases: locks, recalculation queue, ledger, purge."""

import uuid
from collections.abc import Collection
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.reputation.domain.vocabulary import LedgerKind
from cupid_api.modules.reputation.infrastructure.models import (
    AnomalyModel,
    BadgeModel,
    CupidReputationModel,
    DirtyModel,
    LedgerModel,
    RankingEntryModel,
    RewardModel,
    SnapshotModel,
    SpotlightEntryModel,
)

_NS = "cupid.reputation"
SYSTEM = "system"


def _key(account_id: uuid.UUID) -> str:
    return f"{_NS}:{account_id}"


async def lock_cupid(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Serialise everything that writes one Cupid's reputation (until the transaction ends)."""
    await session.execute(
        sa.text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": _key(account_id)}
    )


async def try_lock_cupid(session: AsyncSession, account_id: uuid.UUID) -> bool:
    return bool(
        await session.scalar(
            sa.text("SELECT pg_try_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": _key(account_id)},
        )
    )


_MARK_CHUNK = 5000  # 3 parameters per row, far below PostgreSQL's 65 535 limit


async def mark_dirty(
    session: AsyncSession, ids: Collection[uuid.UUID], reason: str, now: datetime
) -> None:
    """Queue Cupids for recalculation (idempotent). The UPDATE on conflict locks an existing row
    until commit, so a worker cannot consume the mark before this change is visible."""
    wanted = sorted(set(ids))  # one global order: no deadlocks between markers
    if not wanted:
        return
    for start in range(0, len(wanted), _MARK_CHUNK):  # bounded bind parameters (C-10)
        chunk = wanted[start : start + _MARK_CHUNK]
        stmt = pg_insert(DirtyModel).values(
            [{"account_id": i, "reason": reason, "marked_at": now} for i in chunk]
        )
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=[DirtyModel.account_id],
                set_={"reason": stmt.excluded.reason, "marked_at": stmt.excluded.marked_at},
            )
        )


def ledger(
    session: AsyncSession,
    account_id: uuid.UUID,
    kind: LedgerKind,
    now: datetime,
    policy_version: str,
    *,
    detail: dict[str, Any] | None = None,
    actor: str = SYSTEM,
) -> None:
    """Append an entry (codes, levels, badge ids and bands only: never scores, names or people)."""
    session.add(
        LedgerModel(
            account_id=account_id,
            kind=kind.value,
            detail=detail or {},
            actor=actor[:120],
            policy_version=policy_version,
            occurred_at=now,
        )
    )


async def purge_cupid(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Erase everything of a deleted Cupid except the ledger (ids only, purged by retention)."""
    for model in (
        RankingEntryModel,
        SnapshotModel,
        AnomalyModel,
        BadgeModel,
        RewardModel,
        SpotlightEntryModel,
        DirtyModel,
        CupidReputationModel,
    ):
        await session.execute(
            sa.delete(model)
            .where(model.account_id == account_id)
            .execution_options(synchronize_session=False)
        )


async def reputation_row(
    session: AsyncSession, account_id: uuid.UUID, *, for_update: bool = False
) -> CupidReputationModel | None:
    stmt = sa.select(CupidReputationModel).where(CupidReputationModel.account_id == account_id)
    if for_update:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).one_or_none()
