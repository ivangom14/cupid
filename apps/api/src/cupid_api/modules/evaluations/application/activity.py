"""A Cupid's OWN activity and history (contract §5.5). Everything from the Cupid's own rows.

Counters come from `evaluation_cupid_daily` (UTC days), maintained in the vote's transaction and
reconciled from the votes. Never anything about pairs, counters of a pair, support or other
Cupids. History carries only the decision and its date (no profiles, no photos).
"""

import base64
import binascii
import uuid
from datetime import UTC, date, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.evaluations.application.context import EvaluationsContext
from cupid_api.modules.evaluations.infrastructure.models import CupidDailyModel, EvaluationModel
from cupid_api.modules.evaluations.presentation import schemas as s
from cupid_api.modules.matchmaking.application import errors as mm_err
from cupid_api.modules.profiles.application.matchmaking_facts import cupid_enabled

RECENT_DAYS = 14


def utc_day(moment: datetime) -> date:
    return moment.astimezone(UTC).date()


def _counts(fits: int, no_fits: int) -> s.ActivityCounts:
    return s.ActivityCounts(evaluated=fits + no_fits, fits=fits, no_fits=no_fits)


async def require_cupid(session: AsyncSession, cupid_id: uuid.UUID, now: datetime) -> None:
    """403 `cupid_role_required` unless the account is an active, Cupid-ready Cupid."""
    if not await cupid_enabled(session, cupid_id, now.date()):
        raise mm_err.cupid_role_required()


async def totals(session: AsyncSession, cupid_id: uuid.UUID) -> s.ActivityCounts:
    row = (
        await session.execute(
            sa.select(
                sa.func.coalesce(sa.func.sum(CupidDailyModel.fits), 0),
                sa.func.coalesce(sa.func.sum(CupidDailyModel.no_fits), 0),
            ).where(CupidDailyModel.cupid_account_id == cupid_id)
        )
    ).one()
    return _counts(int(row[0]), int(row[1]))


async def today_total(session: AsyncSession, cupid_id: uuid.UUID, now: datetime) -> int:
    row = (
        await session.execute(
            sa.select(CupidDailyModel.fits + CupidDailyModel.no_fits).where(
                CupidDailyModel.cupid_account_id == cupid_id, CupidDailyModel.day == utc_day(now)
            )
        )
    ).first()
    return int(row[0]) if row else 0


async def get_activity(
    session: AsyncSession, ctx: EvaluationsContext, cupid_id: uuid.UUID, now: datetime
) -> s.CupidActivity:
    today = utc_day(now)
    first_day = today - timedelta(days=RECENT_DAYS - 1)
    rows = (
        await session.execute(
            sa.select(CupidDailyModel.day, CupidDailyModel.fits, CupidDailyModel.no_fits).where(
                CupidDailyModel.cupid_account_id == cupid_id,
                CupidDailyModel.day >= today - timedelta(days=29),
            )
        )
    ).all()
    by_day = {r.day: (int(r.fits), int(r.no_fits)) for r in rows}

    def window(days: int) -> s.ActivityCounts:
        start = today - timedelta(days=days - 1)
        fits = sum(f for d, (f, _) in by_day.items() if start <= d <= today)
        no_fits = sum(n for d, (_, n) in by_day.items() if start <= d <= today)
        return _counts(fits, no_fits)

    recent = []
    for offset in range(RECENT_DAYS):
        day = first_day + timedelta(days=offset)
        fits, no_fits = by_day.get(day, (0, 0))
        recent.append(s.ActivityDay(day=day, evaluated=fits + no_fits, fits=fits, no_fits=no_fits))
    last = await session.scalar(
        sa.select(sa.func.max(CupidDailyModel.last_at)).where(
            CupidDailyModel.cupid_account_id == cupid_id
        )
    )
    cap = ctx.policy.abuse.daily_cap
    return s.CupidActivity(
        totals=await totals(session, cupid_id),
        today=window(1),
        last7_days=window(7),
        last30_days=window(30),
        recent_days=recent,
        last_evaluated_at=last,
        daily_limit=cap,
        remaining_today=max(0, cap - window(1).evaluated),
    )


# ------------------------------------------------------------------------------ history
class InvalidCursorError(ValueError):
    """The opaque cursor is not one this API issued."""


def encode_cursor(created_at: datetime, evaluation_id: uuid.UUID) -> str:
    raw = f"{created_at.astimezone(UTC).isoformat()}|{evaluation_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, ident = raw.split("|")
        moment = datetime.fromisoformat(stamp)
        if moment.tzinfo is None:
            raise ValueError
        return moment, uuid.UUID(ident)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise InvalidCursorError from exc


async def history(
    session: AsyncSession, cupid_id: uuid.UUID, cursor: str | None, limit: int
) -> s.EvaluationHistoryPage:
    stmt = (
        sa.select(EvaluationModel.id, EvaluationModel.decision, EvaluationModel.created_at)
        .where(EvaluationModel.cupid_account_id == cupid_id)
        .order_by(EvaluationModel.created_at.desc(), EvaluationModel.id.desc())
        .limit(limit + 1)
    )
    if cursor is not None:
        moment, ident = decode_cursor(cursor)
        stmt = stmt.where(
            sa.tuple_(EvaluationModel.created_at, EvaluationModel.id) < (moment, ident)
        )
    rows = (await session.execute(stmt)).all()
    page = rows[:limit]
    items = [
        s.EvaluationHistoryItem(
            id=r.id, decision=s.EvaluationDecision(r.decision), evaluated_at=r.created_at
        )
        for r in page
    ]
    next_cursor = encode_cursor(page[-1].created_at, page[-1].id) if len(rows) > limit else None
    return s.EvaluationHistoryPage(items=items, next_cursor=next_cursor)
