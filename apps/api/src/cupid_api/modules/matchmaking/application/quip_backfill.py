"""Generate quips ahead of time for the pairs of open assignments (S1, operator CLI).

Same path as `GET /cupid/assignments/{id}/quip`: each pair is revalidated live through ONE of its
open assignments (`authorize_assignment`, without marking it delivered) and the quip goes through
`get_or_generate`, so the claim, the daily cap, the retries and the fallback are exactly the
route's. Sequential on purpose (no bursts against the provider). Only pairs a Cupid can actually
be shown are sent: closed, expired or invalid assignments are skipped. Reports counts only.
"""

import uuid
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.llm import DisabledGenerator
from cupid_api.modules.matchmaking.application.assignment import authorize_assignment
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.application.errors import AssignmentError
from cupid_api.modules.matchmaking.application.pairs import OPEN_STATUSES
from cupid_api.modules.matchmaking.application.quips import QuipSource, get_or_generate
from cupid_api.modules.matchmaking.infrastructure.models import AssignmentModel
from cupid_api.modules.profiles.application.matchmaking_facts import public_views_many
from cupid_api.modules.safety.domain.errors import SafetyError


@dataclass
class BackfillReport:
    disabled: bool = False
    pairs: int = 0
    generated: int = 0  # ready (new or already stored) for the current profiles
    fallback: int = 0  # provider failed, cap reached or retry not due: try again later
    skipped: int = 0  # no longer showable (expired, invalidated, role or capability gone)

    def as_counts(self) -> dict[str, object]:
        return dict(self.__dict__)


async def _open_assignments(
    session: AsyncSession, limit: int | None
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """(assignment, cupid) of every pair with an open assignment, oldest first, one per pair."""
    first = (
        sa.select(AssignmentModel.id, AssignmentModel.cupid_account_id, AssignmentModel.assigned_at)
        .where(AssignmentModel.status.in_(OPEN_STATUSES))
        .ext(distinct_on(AssignmentModel.pair_id))
        .order_by(AssignmentModel.pair_id, AssignmentModel.assigned_at)
        .subquery()
    )
    query = sa.select(first.c.id, first.c.cupid_account_id).order_by(first.c.assigned_at)
    if limit is not None:
        query = query.limit(limit)
    return [(row.id, row.cupid_account_id) for row in (await session.execute(query)).all()]


async def backfill_quips(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: MatchmakingContext,
    *,
    limit: int | None = None,
) -> BackfillReport:
    report = BackfillReport()
    if isinstance(ctx.generator, DisabledGenerator):
        report.disabled = True
        return report
    async with sessionmaker() as session:
        targets = await _open_assignments(session, limit)
        await session.rollback()
    for assignment_id, cupid_id in targets:
        report.pairs += 1
        now = ctx.now()
        async with sessionmaker() as session:
            try:
                item = await authorize_assignment(session, ctx, cupid_id, assignment_id, now)
            except (AssignmentError, SafetyError):
                report.skipped += 1
                continue
            members = {item.pair.account_low, item.pair.account_high}
            profiles = await public_views_many(session, members, now.date())
            pair = item.pair
            # Nothing is marked delivered; end the transaction (the sessionmaker keeps loaded
            # objects) so no connection or lock is held while the provider is called.
            await session.commit()
        result = await get_or_generate(sessionmaker, ctx, pair, profiles, now)
        if result.source is QuipSource.GENERATED:
            report.generated += 1
        else:
            report.fallback += 1
    return report
