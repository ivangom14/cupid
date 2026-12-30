"""Generation, reuse and fallback of pair quips (S1, contract §3).

Concurrency: a short transaction claims the pair (`INSERT … ON CONFLICT DO UPDATE … WHERE …
RETURNING`), the provider is called OUTSIDE any transaction, and the result is written only if
the claim token still matches. Claims are serialised by one advisory lock so the daily cap is
exact. Provider and persistence failures never reach the caller: they become a local fallback.
Logs carry event names and error codes only (never text, context or ids).
"""

import asyncio
import logging
import math
import uuid
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.llm import DisabledGenerator, LlmError, LlmErrorCode
from cupid_api.modules.matchmaking.application.context import MatchmakingContext
from cupid_api.modules.matchmaking.domain.quip_fallbacks import fallback_quip
from cupid_api.modules.matchmaking.domain.quips import (
    QUIP_POLICY,
    QuipContext,
    QuipPolicy,
    QuipRejected,
    build_context,
    fingerprint,
    render_prompt,
    system_prompt,
    validate_output,
)
from cupid_api.modules.matchmaking.infrastructure.models import PairModel
from cupid_api.modules.matchmaking.infrastructure.quip_models import PairQuipModel as Q
from cupid_api.modules.profiles.domain.models import PublicProfile

logger = logging.getLogger("cupid_api.matchmaking.quips")

QUIP_CLAIM_LOCK = (50_014, 1)
# Retrying the same content after these would only spend money again.
_TERMINAL_ERRORS = frozenset({LlmErrorCode.REFUSED.value})
# In-process counters by event (operators: see also `quip_stats`).
metrics: Counter[str] = Counter()


class QuipSource(StrEnum):
    GENERATED = "generated"
    FALLBACK = "fallback"


@dataclass(frozen=True)
class QuipResult:
    text: str
    source: QuipSource
    retry_after_seconds: int | None = None


@dataclass(frozen=True)
class _Claim:
    token: uuid.UUID
    attempts: int


def _event(name: str, error_code: str | None = None, rule: str | None = None) -> None:
    metrics[name] += 1
    logger.info("quip event", extra={"quip_event": name, "error_code": error_code, "rule": rule})


async def stored_quips_many(
    session: AsyncSession,
    pair_ids: list[uuid.UUID],
    fingerprints: Mapping[uuid.UUID, str],
) -> dict[uuid.UUID, str]:
    """Ready texts whose fingerprint is the current one, in one query (never generates)."""
    if not pair_ids:
        return {}
    rows = await session.execute(
        sa.select(Q.pair_id, Q.context_fingerprint, Q.text).where(
            Q.pair_id.in_(pair_ids), Q.status == "ready"
        )
    )
    return {
        r.pair_id: r.text
        for r in rows.all()
        if r.text is not None and fingerprints.get(r.pair_id) == r.context_fingerprint
    }


def _fallback(
    pair: PairModel, profiles: Mapping[uuid.UUID, PublicProfile], retry: int | None = None
) -> QuipResult:
    low, high = profiles.get(pair.account_low), profiles.get(pair.account_high)
    shared = set(low.interests) & set(high.interests) if low and high else set()
    return QuipResult(fallback_quip(pair.id, shared), QuipSource.FALLBACK, retry)


async def get_or_generate(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: MatchmakingContext,
    pair: PairModel,
    profiles: Mapping[uuid.UUID, PublicProfile],
    now: datetime,
    policy: QuipPolicy = QUIP_POLICY,
) -> QuipResult:
    """The stored quip of the current context, a new one, or a fallback. Never raises for
    provider or persistence failures. The caller must already have authorised the pair."""
    low, high = profiles.get(pair.account_low), profiles.get(pair.account_high)
    if low is None or high is None:
        return _fallback(pair, profiles)
    context = build_context(low, high, policy)
    digest = fingerprint(context, policy)
    disabled = isinstance(ctx.generator, DisabledGenerator)
    try:
        async with sessionmaker() as session:
            stored = await stored_quips_many(session, [pair.id], {pair.id: digest})
            if pair.id in stored:
                return QuipResult(stored[pair.id], QuipSource.GENERATED)
            if disabled:  # no row, no call
                return _fallback(pair, profiles)
            claim = await _claim(session, ctx, pair.id, digest, now, policy)
            if claim is None:
                return await _lost(session, pair, profiles, digest, now, policy)
            await session.commit()
    except SQLAlchemyError as exc:
        _event("persistence_error", type(exc).__name__)
        return _fallback(pair, profiles)
    return await _generate(sessionmaker, ctx, pair, profiles, context, claim, now, policy)


async def _calls_today(session: AsyncSession, today: date) -> int:
    total = await session.scalar(sa.select(sa.func.sum(Q.day_calls)).where(Q.called_on == today))
    return int(total or 0)


async def _claim(
    session: AsyncSession,
    ctx: MatchmakingContext,
    pair_id: uuid.UUID,
    digest: str,
    now: datetime,
    policy: QuipPolicy,
) -> _Claim | None:
    """Atomically take the right to call the provider for this pair and context (or None)."""
    today = now.astimezone(UTC).date()
    await session.execute(
        sa.text("SELECT pg_advisory_xact_lock(:a, :b)"),
        {"a": QUIP_CLAIM_LOCK[0], "b": QUIP_CLAIM_LOCK[1]},
    )
    if await _calls_today(session, today) >= ctx.settings.llm_daily_generation_cap:
        return None
    token = uuid.uuid4()
    changed = Q.context_fingerprint != digest
    values = {
        "status": "generating",
        "context_fingerprint": digest,
        "policy_version": policy.version,
        "provider": ctx.settings.llm_provider,
        "model": ctx.settings.llm_model,
        "claim_token": token,
        "lease_until": now + timedelta(seconds=policy.lease_seconds),
        "called_on": today,
        "updated_at": now,
    }
    statement = (
        pg_insert(Q)
        .values(pair_id=pair_id, generations=1, attempts=1, day_calls=1, created_at=now, **values)
        .on_conflict_do_update(
            index_elements=[Q.pair_id],
            set_={
                **values,
                "text": None,
                "next_attempt_at": None,
                "last_error": None,
                "generated_at": None,
                # A new context starts a clean analysis record.
                "rejected_output": sa.case((changed, sa.null()), else_=Q.rejected_output),
                "rejected_rule": sa.case((changed, sa.null()), else_=Q.rejected_rule),
                "rejected_at": sa.case((changed, sa.null()), else_=Q.rejected_at),
                "generations": sa.case((changed, Q.generations + 1), else_=Q.generations),
                "attempts": sa.case((changed, 1), else_=Q.attempts + 1),
                "day_calls": sa.case((Q.called_on == today, Q.day_calls + 1), else_=1),
            },
            where=sa.and_(
                sa.or_(Q.status != "generating", Q.lease_until <= now),
                sa.or_(
                    sa.and_(changed, Q.generations < policy.max_generations_per_pair),
                    # Same context: a due retry, or a claim abandoned by a crash.
                    sa.and_(
                        Q.context_fingerprint == digest,
                        Q.attempts < policy.max_attempts_per_fingerprint,
                        sa.or_(
                            Q.status == "generating",
                            sa.and_(Q.status == "failed", Q.next_attempt_at <= now),
                        ),
                    ),
                ),
            ),
        )
        .returning(Q.attempts)
    )
    attempts = (await session.execute(statement)).scalar_one_or_none()
    return None if attempts is None else _Claim(token, int(attempts))


async def _lost(
    session: AsyncSession,
    pair: PairModel,
    profiles: Mapping[uuid.UUID, PublicProfile],
    digest: str,
    now: datetime,
    policy: QuipPolicy,
) -> QuipResult:
    """No claim: somebody else is generating, a retry is not due yet, or a limit is reached."""
    row = await session.scalar(sa.select(Q).where(Q.pair_id == pair.id))
    if row is None:  # daily cap
        _event("daily_cap")
        return _fallback(pair, profiles)
    if row.status == "ready" and row.context_fingerprint == digest and row.text:
        return QuipResult(row.text, QuipSource.GENERATED)
    retry: int | None = None
    if row.status == "generating" and row.lease_until is not None and row.lease_until > now:
        retry = policy.pending_retry_seconds
    elif (
        row.status == "failed"
        and row.context_fingerprint == digest
        and row.next_attempt_at is not None
        and row.next_attempt_at > now
    ):
        retry = math.ceil((row.next_attempt_at - now).total_seconds())
    return _fallback(pair, profiles, retry)


async def _generate(
    sessionmaker: async_sessionmaker[AsyncSession],
    ctx: MatchmakingContext,
    pair: PairModel,
    profiles: Mapping[uuid.UUID, PublicProfile],
    context: QuipContext,
    claim: _Claim,
    now: datetime,
    policy: QuipPolicy,
) -> QuipResult:
    text: str | None = None
    error: str | None = None
    rejected: tuple[str, str] | None = None  # (output, rule), for analysis only
    try:
        async with asyncio.timeout(ctx.settings.llm_timeout_seconds):
            raw = await ctx.generator.generate(system_prompt(policy), render_prompt(context))
        try:
            text = validate_output(raw, policy)
        except QuipRejected as exc:
            error = exc.code
            rejected = (raw.strip()[: policy.rejected_max_chars], exc.rule)
    except TimeoutError:
        error = LlmErrorCode.TIMEOUT.value
    except LlmError as exc:
        error = exc.code.value
    except Exception as exc:  # an adapter bug must not break the evaluation screen
        logger.error("quip generator failed", extra={"error_type": type(exc).__name__})
        error = LlmErrorCode.UNAVAILABLE.value

    retry: int | None = None
    values: dict[str, object] = {"claim_token": None, "lease_until": None, "updated_at": now}
    if text is not None:
        values |= {"status": "ready", "text": text, "generated_at": now}
    else:
        retryable = (
            error not in _TERMINAL_ERRORS and claim.attempts < policy.max_attempts_per_fingerprint
        )
        retry = policy.backoff(claim.attempts) if retryable else None
        values |= {
            "status": "failed",
            "last_error": error,
            "next_attempt_at": now + timedelta(seconds=retry) if retry is not None else None,
        }
        if rejected is not None and ctx.settings.store_rejected_quips:
            values |= {
                "rejected_output": rejected[0],
                "rejected_rule": rejected[1],
                "rejected_at": now,
            }
    try:
        async with sessionmaker() as session:
            written = await session.scalar(
                sa.update(Q)
                .where(Q.pair_id == pair.id, Q.claim_token == claim.token)
                .values(**values)
                .returning(Q.pair_id)
            )
            await session.commit()
    except SQLAlchemyError as exc:
        _event("persistence_error", type(exc).__name__)
        return _fallback(pair, profiles)
    if text is None:
        _event("failed", error, rejected[1] if rejected else None)
        return _fallback(pair, profiles, retry)
    if written is None:  # the lease expired and somebody else took over (or the pair is gone)
        _event("claim_lost")
        return _fallback(pair, profiles, policy.pending_retry_seconds)
    _event("generated")
    return QuipResult(text, QuipSource.GENERATED)


async def quip_stats(session: AsyncSession) -> dict[str, object]:
    """Aggregate counters for operators (never a text or a pair)."""

    async def counts(column: sa.orm.InstrumentedAttribute[Any]) -> dict[str, int]:
        rows = await session.execute(
            sa.select(column, sa.func.count()).where(column.is_not(None)).group_by(column)
        )
        return {str(k): int(v) for k, v in rows.all()}

    today = datetime.now(UTC).date()
    return {
        "byStatus": await counts(Q.status),
        "byProvider": await counts(Q.provider),
        "byError": await counts(Q.last_error),
        "byRejectedRule": await counts(Q.rejected_rule),
        "providerCallsToday": await _calls_today(session, today),
    }
