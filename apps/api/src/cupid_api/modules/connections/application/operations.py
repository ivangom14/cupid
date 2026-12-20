"""Idempotent operations of the module (ADR 0020 §2). OWNER: subagent B.

`connection_operations (account_id, operation_id)` is the primary key. The same `operationId` with
the same request (kind + subject + request key) replays the STORED result; with anything else it is
`operation_id_reused`. Callers look the operation up BEFORE and again AFTER taking the row lock, so
two simultaneous requests with the same id make one change. A primary-key violation (the same id
used at once for two subjects) rolls back and retries: the second attempt then reports the reuse.
"""

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime

import sqlalchemy as sa
from psycopg import errors as pg_errors
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application import errors as err
from cupid_api.modules.connections.application.views import OperationResult
from cupid_api.modules.connections.infrastructure.models import MatchModel, OperationModel

_RETRIES = 3


async def run_idempotent[T](session: AsyncSession, attempt: Callable[[], Awaitable[T]]) -> T:
    """Run one use case, retrying lost races (unique violations, deadlocks) with the same ids."""
    for n in range(_RETRIES):
        try:
            return await attempt()
        except IntegrityError:
            await session.rollback()
            if n == _RETRIES - 1:
                raise
        except DBAPIError as exc:
            await session.rollback()
            retryable = isinstance(
                exc.orig, pg_errors.DeadlockDetected | pg_errors.SerializationFailure
            )
            if not retryable or n == _RETRIES - 1:
                raise
        except err.ConnectionError_:
            await session.rollback()  # release the row locks; a no-op after an explicit commit
            raise
    raise AssertionError  # pragma: no cover


async def find(
    session: AsyncSession, account_id: uuid.UUID, operation_id: uuid.UUID
) -> OperationModel | None:
    return await session.scalar(
        sa.select(OperationModel)
        .where(OperationModel.account_id == account_id, OperationModel.operation_id == operation_id)
        .execution_options(populate_existing=True)
    )


def to_result(op: OperationModel, *, replayed: bool) -> OperationResult:
    ended = op.kind == "end_match"
    return OperationResult(
        operation_id=op.operation_id,
        kind=op.kind,
        recommendation_id=None if ended else op.subject_id,
        state=None if ended else op.result_state,
        match_id=op.subject_id if ended else op.match_id,
        match_status=op.result_state if ended else ("active" if op.match_id else None),
        recorded_at=op.created_at,
        replayed=replayed,
    )


async def replay_of(
    session: AsyncSession,
    account_id: uuid.UUID,
    operation_id: uuid.UUID,
    kind: str,
    subject_id: uuid.UUID,
    request_key: str,
) -> OperationResult | None:
    """The stored result when this exact request was already processed, None when the id is new,
    `operation_id_reused` when the id belongs to another request."""
    op = await find(session, account_id, operation_id)
    if op is None:
        return None
    if op.kind == kind and op.subject_id == subject_id and op.request_key == request_key:
        return await live_result(session, op)
    raise err.operation_id_reused()


async def live_result(session: AsyncSession, op: OperationModel) -> OperationResult:
    """The stored result with the match status read NOW: a replay never reports as `active` a
    match that has since ended (finalised, blocked, deleted account...)."""
    result = to_result(op, replayed=True)
    if op.kind == "end_match" or op.match_id is None:
        return result
    status = await session.scalar(sa.select(MatchModel.status).where(MatchModel.id == op.match_id))
    return OperationResult(
        operation_id=result.operation_id,
        kind=result.kind,
        recommendation_id=result.recommendation_id,
        state=result.state,
        match_id=result.match_id,
        match_status="active" if status == "active" else "ended",  # no other detail leaks
        recorded_at=result.recorded_at,
        replayed=True,
    )


def store(
    session: AsyncSession,
    account_id: uuid.UUID,
    operation_id: uuid.UUID,
    kind: str,
    subject_id: uuid.UUID,
    request_key: str,
    result_state: str,
    match_id: uuid.UUID | None,
    now: datetime,
) -> OperationResult:
    """Add the operation row to the caller's transaction; returns the (first) result."""
    op = OperationModel(
        account_id=account_id,
        operation_id=operation_id,
        kind=kind,
        subject_id=subject_id,
        request_key=request_key,
        result_state=result_state,
        match_id=match_id,
        created_at=now,
    )
    session.add(op)
    return to_result(op, replayed=False)
