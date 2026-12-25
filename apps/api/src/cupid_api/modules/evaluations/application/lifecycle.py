"""Identity lifecycle listener of evaluations (contract §5.6).

Registered BEFORE matchmaking's: when a Cupid is deleted, matchmaking erases their assignments and
pairs (which would sever the votes from their pair/cycle); this listener runs first, while the
links still exist, so it can recompute exactly the cycles the Cupid's votes counted in.

* Deleted Cupid: votes -> `invalidated` (`account_deleted`), anonymised (`cupid_account_id`,
  pair, members and assignment cleared, `detached_at` set), affected aggregates recomputed,
  daily activity and signals deleted. The votes keep no link to any person.
* Deleted candidate: matchmaking deletes their pairs and PostgreSQL detaches the votes
  (`ON DELETE SET NULL`); `detached_at` is stamped right after the commit (`after_account_deleted`)
  and, as a safety net, by the periodic sweep and the reconciliation.
"""

import logging
import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.evaluations.application.aggregates import recompute_cycle
from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.application.cycles import mark_detached
from cupid_api.modules.evaluations.infrastructure.models import (
    CupidDailyModel,
    EvaluationModel,
    SignalModel,
)
from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.matchmaking.application import evaluation_hooks as hooks

logger = logging.getLogger("cupid_api.evaluations")


class EvaluationsLifecycle:
    def __init__(
        self, ctx: EvaluationsContext, sessionmaker: async_sessionmaker[AsyncSession]
    ) -> None:
        self._ctx = ctx
        self._sessionmaker = sessionmaker

    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        await hooks.lock_cupid(session, account_id)
        affected = (
            await session.execute(
                sa.select(EvaluationModel.pair_id, EvaluationModel.cycle)
                .where(
                    EvaluationModel.cupid_account_id == account_id,
                    EvaluationModel.pair_id.is_not(None),
                    EvaluationModel.status == "valid",
                )
                .distinct()
            )
        ).all()
        await session.execute(
            sa.update(EvaluationModel)
            .where(EvaluationModel.cupid_account_id == account_id)
            .values(
                status="invalidated",
                invalid_reason="account_deleted",
                invalidated_at=now,
                invalidated_by="system",
                cupid_account_id=None,
                pair_id=None,
                member_low=None,
                member_high=None,
                assignment_id=None,
                detached_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        for pair_id, cycle in sorted(
            ((p, c) for p, c in affected if p is not None), key=lambda r: (str(r[0]), r[1])
        ):
            await recompute_cycle(session, self._ctx, pair_id, cycle, now)
        await session.execute(
            sa.delete(CupidDailyModel).where(CupidDailyModel.cupid_account_id == account_id)
        )
        await session.execute(
            sa.delete(SignalModel).where(SignalModel.cupid_account_id == account_id)
        )

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        """Nothing to do: matchmaking invalidates the affected pairs, whose votes stay valid in
        their cycle (ADR 0017: the effective state is `invalidated`, the history is kept)."""

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        """Stamp `detached_at` on the votes matchmaking just detached. Best effort, never raises."""
        try:
            await mark_detached(session, self._ctx.now())
            await session.commit()
        except Exception as exc:
            # B-05: the type only (a traceback may carry PostgreSQL DETAIL with row data).
            logger.error(
                "evaluations: detaching votes failed", extra={"error_type": type(exc).__name__}
            )
            await session.rollback()
            return True
        return False
