"""Operator aggregates of the recommendation funnel (contract 07 §7). OWNER: subagent A.

Counts only, computed locally with aggregate queries (never a person's data, nothing is sent to
external services). Denominators are NOT mixed: every unit (pair, opportunity, participation,
person, day) has its own block.
"""

from datetime import datetime, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from cupid_api.modules.connections.infrastructure.models import (
    EventModel,
    MatchModel,
    OpportunityModel,
    ParticipantModel,
)
from cupid_api.modules.evaluations.application.queries import collect_stats as evaluation_stats
from cupid_api.modules.identity.application.facts import test_account_ids
from cupid_api.modules.matchmaking.application.queries import collect_stats as matchmaking_stats

_DAYS = 30


async def _counts(session: AsyncSession, column: Any, where: Any = None) -> dict[str, int]:
    stmt = sa.select(column, sa.func.count()).group_by(column)
    if where is not None:
        stmt = stmt.where(where)
    return {str(k): int(v) for k, v in (await session.execute(stmt)).all()}


async def _scalar(session: AsyncSession, stmt: Any) -> int:
    return int(await session.scalar(stmt) or 0)


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


async def _per_day(session: AsyncSession, column: Any, since: datetime) -> dict[str, int]:
    day = sa.func.date_trunc("day", sa.func.timezone("UTC", column))
    rows = await session.execute(
        sa.select(day, sa.func.count()).where(column >= since).group_by(day).order_by(day)
    )
    return {k.date().isoformat(): int(v) for k, v in rows.all()}


def _real_only() -> tuple[Any, Any, Any, Any]:
    """Phase 14 (ADR 0032): the tables seen through «real people only» views. Cohorts never mix,
    so one member decides; controlled test accounts never reach these business figures."""
    test = test_account_ids()
    opp = aliased(
        OpportunityModel,
        sa.select(OpportunityModel).where(OpportunityModel.account_low.notin_(test)).subquery(),
    )
    part = aliased(
        ParticipantModel,
        sa.select(ParticipantModel).where(ParticipantModel.account_id.notin_(test)).subquery(),
    )
    match = aliased(
        MatchModel, sa.select(MatchModel).where(MatchModel.account_low.notin_(test)).subquery()
    )
    real_opps = sa.select(OpportunityModel.id).where(OpportunityModel.account_low.notin_(test))
    real_matches = sa.select(MatchModel.id).where(MatchModel.account_low.notin_(test))
    event = aliased(
        EventModel,
        sa.select(EventModel)
        .where(
            sa.or_(EventModel.opportunity_id.in_(real_opps), EventModel.match_id.in_(real_matches))
        )
        .subquery(),
    )
    return opp, part, match, event


async def collect_stats(session: AsyncSession, now: datetime) -> dict[str, Any]:
    opp, part, MatchModel, EventModel = _real_only()
    mm = await matchmaking_stats(session)
    ev = await evaluation_stats(session, now)

    # ---- Pairs
    pairs_by_status: dict[str, int] = mm["pairsByStatus"]
    with_opportunity = await _scalar(session, sa.select(sa.func.count(sa.distinct(opp.pair_id))))
    matches_total = await _scalar(session, sa.select(sa.func.count()).select_from(MatchModel))
    supported_now = int(ev["cycles"]["openBySupportState"].get("supported", 0))
    pairs = {
        "generated": sum(pairs_by_status.values()),
        "byStatus": pairs_by_status,
        "evaluatedCurrentCycle": int(ev["cycles"]["openWithVotes"]),
        "supportedCurrentCycle": supported_now,
        "withOpportunityEver": with_opportunity,
        "withMatch": matches_total,
    }

    # ---- Opportunities
    by_status = await _counts(session, opp.status)
    opportunities = {
        "total": sum(by_status.values()),
        "byStatus": by_status,
        "closedByReason": await _counts(session, opp.close_reason, opp.status == "closed"),
        "matchedOfClosedOrMatched": _ratio(
            by_status.get("matched", 0), by_status.get("matched", 0) + by_status.get("closed", 0)
        ),
        "avgHoursToMatch": round(
            float(
                await session.scalar(
                    sa.select(
                        sa.func.avg(sa.func.extract("epoch", opp.matched_at - opp.created_at))
                    ).where(opp.status == "matched")
                )
                or 0
            )
            / 3600,
            2,
        ),
    }

    # ---- Participations (individual recommendations)
    closed = opp.status == "closed"
    participations = {
        "total": await _scalar(session, sa.select(sa.func.count()).select_from(part)),
        "delivered": await _scalar(
            session, sa.select(sa.func.count()).where(part.delivered_at.is_not(None))
        ),
        "viewed": await _scalar(
            session, sa.select(sa.func.count()).where(part.viewed_at.is_not(None))
        ),
        "byState": await _counts(session, part.state),
        "unansweredAtClose": await _scalar(
            session,
            sa.select(sa.func.count())
            .select_from(part)
            .join(opp, opp.id == part.opportunity_id)
            .where(closed, part.state == "pending"),
        ),
        "undone": await _scalar(
            session, sa.select(sa.func.coalesce(sa.func.sum(part.reversals), 0))
        ),
        "recovered": await _scalar(
            session, sa.select(sa.func.coalesce(sa.func.sum(part.recoveries), 0))
        ),
    }

    # ---- People
    people_with_recommendation = await _scalar(
        session, sa.select(sa.func.count(sa.distinct(part.account_id)))
    )
    matched_people = sa.union(
        sa.select(MatchModel.account_low.label("a")), sa.select(MatchModel.account_high.label("a"))
    ).subquery()
    per_person = (
        sa.select(sa.func.count().label("n"))
        .select_from(part)
        .join(opp, opp.id == part.opportunity_id)
        .where(opp.status == "open")
        .group_by(part.account_id)
        .subquery()
    )
    dist = (
        await session.execute(
            sa.select(
                sa.func.coalesce(sa.func.avg(per_person.c.n), 0),
                sa.func.coalesce(sa.func.max(per_person.c.n), 0),
                sa.func.coalesce(sa.func.percentile_cont(0.9).within_group(per_person.c.n), 0),
            )
        )
    ).one()
    people = {
        "eligibleCandidates": int(mm["candidates"]),
        "withRecommendationEver": people_with_recommendation,
        "withMatch": await _scalar(
            session, sa.select(sa.func.count(sa.distinct(matched_people.c.a)))
        ),
        "openRecommendationsPerPerson": {
            "avg": round(float(dist[0]), 2),
            "max": int(dist[1]),
            "p90": round(float(dist[2]), 2),
        },
    }

    # ---- Matches, events and days (UTC)
    since = now - timedelta(days=_DAYS)
    return {
        "pairs": pairs,
        "opportunities": opportunities,
        "participations": participations,
        "people": people,
        "matches": {
            "byStatus": await _counts(session, MatchModel.status),
            "endedByReason": await _counts(
                session, MatchModel.end_reason, MatchModel.status != "active"
            ),
        },
        "events": await _counts(session, EventModel.kind),
        "perDayUtc": {
            "windowDays": _DAYS,
            "opportunitiesCreated": await _per_day(session, opp.created_at, since),
            "matchesCreated": await _per_day(session, MatchModel.created_at, since),
        },
    }
