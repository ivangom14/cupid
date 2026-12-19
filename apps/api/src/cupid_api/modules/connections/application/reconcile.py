"""Reconciliation and retention of the connections module (ADR 0019 §2). OWNER: subagent A.

Report-only by default; `fix=True` repairs what can be repaired SAFELY through the real services
(creating the missing opportunities with `generate_one`, clearing orphan pair locks). Differences
that need a human (a match without its opportunity, participants ≠ 2) are only reported. Samples
carry ids, never personal data.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.connections.application.expiry import expire_due
from cupid_api.modules.connections.application.generation import (
    CREATED,
    DEFERRED_CAPS,
    _attempt,
    plan_batch,
)
from cupid_api.modules.connections.infrastructure.models import (
    EventModel,
    EvidenceModel,
    MatchModel,
    OperationModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.evaluations.application.support_queries import supported_pairs
from cupid_api.modules.matchmaking.application import connection_hooks as hooks

_SAMPLES = 20

# Read-only views of tables owned by other modules (columns this report needs, nothing else).
_PAIR_LOCKS = sa.table(
    "matchmaking_pairs", sa.column("id", sa.Uuid), sa.column("recommendation_lock", sa.Text)
)
_VOTES = sa.table("evaluations", sa.column("id", sa.Uuid), sa.column("status", sa.Text))


@dataclass
class ReconcileReport:
    missing_opportunities: int = 0  # supported + valid + no opportunity (and not deferred)
    created: int = 0  # --fix: opportunities created
    deferred_caps: int = 0  # missing but capped: normal, retried later
    orphan_locks: int = 0
    locks_cleared: int = 0  # --fix
    matched_without_match: int = 0
    wrong_participant_count: int = 0
    overdue_open: int = 0  # open past `expires_at` (the loop has not closed them yet)
    expired_now: int = 0  # --fix
    invalid_evidence: int = 0  # informational: evidence of votes invalidated later
    samples: list[dict[str, Any]] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        """No actionable difference (deferred and informational counts do not matter)."""
        return not (
            self.missing_opportunities
            or self.orphan_locks
            or self.matched_without_match
            or self.wrong_participant_count
            or self.overdue_open
        )

    def as_counts(self) -> dict[str, int]:
        return {
            "missing_opportunities": self.missing_opportunities,
            "created": self.created,
            "deferred_caps": self.deferred_caps,
            "orphan_locks": self.orphan_locks,
            "locks_cleared": self.locks_cleared,
            "matched_without_match": self.matched_without_match,
            "wrong_participant_count": self.wrong_participant_count,
            "overdue_open": self.overdue_open,
            "expired_now": self.expired_now,
            "invalid_evidence_info": self.invalid_evidence,
        }

    def sample(self, kind: str, ident: uuid.UUID) -> None:
        if len(self.samples) < _SAMPLES:
            self.samples.append({"kind": kind, "id": str(ident)})


async def _orphan_locks(session: AsyncSession) -> list[tuple[uuid.UUID, str]]:
    """Pair locks with no opportunity that justifies them."""
    opp = OpportunityModel
    live_recommended = sa.exists().where(opp.pair_id == _PAIR_LOCKS.c.id, opp.status == "open")
    live_matched = sa.exists().where(opp.pair_id == _PAIR_LOCKS.c.id, opp.status == "matched")
    live_declined = sa.exists().where(
        opp.pair_id == _PAIR_LOCKS.c.id, opp.status == "closed", opp.close_reason == "declined"
    )
    rows = await session.execute(
        sa.select(_PAIR_LOCKS.c.id, _PAIR_LOCKS.c.recommendation_lock).where(
            _PAIR_LOCKS.c.recommendation_lock.is_not(None),
            sa.or_(
                sa.and_(_PAIR_LOCKS.c.recommendation_lock == "recommended", ~live_recommended),
                sa.and_(_PAIR_LOCKS.c.recommendation_lock == "matched", ~live_matched),
                sa.and_(_PAIR_LOCKS.c.recommendation_lock == "declined", ~live_declined),
            ),
        )
    )
    return [(r.id, r.recommendation_lock) for r in rows.all()]


async def reconcile(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: ConnectionsContext,
    now: datetime,
    *,
    fix: bool = False,
) -> ReconcileReport:
    report = ReconcileReport()
    opp, part = OpportunityModel, ParticipantModel

    # 1. Supported + valid pairs without an opportunity (the recovery path of the hybrid design).
    cursor: str | None = None
    while True:
        async with sessionmaker() as session:
            page = await supported_pairs(session, cursor=cursor, limit=ctx.policy.generation_batch)
            ready, _skipped = await plan_batch(session, ctx, page.items, now)
            await session.rollback()
        for pair in ready:
            if not fix:
                report.missing_opportunities += 1
                report.sample("missing_opportunity", pair.pair_id)
                continue
            outcome = await _attempt(sessionmaker, ctx, pair, now)
            if outcome == CREATED:
                report.created += 1
                report.missing_opportunities += 1
            elif outcome == DEFERRED_CAPS:
                report.deferred_caps += 1
        if page.next_cursor is None:
            break
        cursor = page.next_cursor

    async with sessionmaker() as session:
        # 2. Orphan pair locks.
        orphans = await _orphan_locks(session)
        report.orphan_locks = len(orphans)
        for pair_id, kind in orphans:
            report.sample(f"orphan_lock_{kind}", pair_id)
        if fix and orphans:
            await hooks.set_recommendation_lock(session, {pid: None for pid, _k in orphans})
            report.locks_cleared = len(orphans)
            await session.commit()

        # 3. `matched` opportunities with no match row.
        no_match = (
            await session.scalars(
                sa.select(opp.id).where(
                    opp.status == "matched",
                    ~sa.exists().where(MatchModel.opportunity_id == opp.id),
                )
            )
        ).all()
        report.matched_without_match = len(no_match)
        for oid in no_match:
            report.sample("matched_without_match", oid)

        # 4. Opportunities whose participations are not exactly two. A match whose account was
        # deleted keeps the opportunity as history but loses that person's participation (ADR
        # 0020 §10): fewer than two is then expected, not a difference (D-05).
        deleted_side = sa.exists().where(
            MatchModel.opportunity_id == opp.id,
            MatchModel.end_reason == "account_deleted",
        )
        wrong = (
            await session.scalars(
                sa.select(opp.id)
                .outerjoin(part, part.opportunity_id == opp.id)
                .group_by(opp.id)
                .having(
                    sa.or_(
                        sa.func.count(part.id) > 2,
                        sa.and_(sa.func.count(part.id) < 2, ~deleted_side),
                    )
                )
            )
        ).all()
        report.wrong_participant_count = len(wrong)
        for oid in wrong:
            report.sample("wrong_participant_count", oid)

        # 5. Open opportunities past their expiry.
        overdue = int(
            await session.scalar(
                sa.select(sa.func.count()).where(opp.status == "open", opp.expires_at <= now)
            )
            or 0
        )
        report.overdue_open = overdue
        if fix and overdue:
            while True:
                closed = await expire_due(session, ctx, now)
                await session.commit()
                report.expired_now += closed
                if closed < ctx.policy.expiry_batch:
                    break
            report.overdue_open = max(0, overdue - report.expired_now)

        # 6. Informational: evidence of votes invalidated after the opportunity was created.
        report.invalid_evidence = int(
            await session.scalar(
                sa.select(sa.func.count())
                .select_from(EvidenceModel)
                .join(_VOTES, _VOTES.c.id == EvidenceModel.evaluation_id)
                .where(_VOTES.c.status != "valid")
            )
            or 0
        )
        await session.rollback()
    return report


async def purge(
    sessionmaker: async_sessionmaker[AsyncSession], ctx: ConnectionsContext, now: datetime
) -> dict[str, int]:
    """Delete idempotency records and outbox events older than their retention."""
    policy = ctx.policy
    async with sessionmaker() as session:
        ops = await session.execute(
            sa.delete(OperationModel).where(
                OperationModel.created_at < now - timedelta(days=policy.operations_retention_days)
            )
        )
        events = await session.execute(
            sa.delete(EventModel).where(
                EventModel.occurred_at < now - timedelta(days=policy.events_retention_days)
            )
        )
        await session.commit()
    return {
        "operations": int(getattr(ops, "rowcount", 0) or 0),
        "events": int(getattr(events, "rowcount", 0) or 0),
    }
