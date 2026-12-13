"""Expected failures of the evaluation use cases (mapped by matchmaking's problem+json handler)."""

from datetime import UTC, datetime, timedelta

from cupid_api.modules.matchmaking.application.errors import AssignmentError
from cupid_api.modules.matchmaking.presentation.schemas import MatchmakingErrorCode


def evaluation_conflict() -> AssignmentError:
    return AssignmentError(
        409,
        MatchmakingErrorCode.EVALUATION_CONFLICT,
        "This pair was already evaluated with a different decision.",
    )


def operation_id_reused() -> AssignmentError:
    return AssignmentError(
        409,
        MatchmakingErrorCode.OPERATION_ID_REUSED,
        "This operation id belongs to a different evaluation.",
    )


def operation_not_found() -> AssignmentError:
    return AssignmentError(404, MatchmakingErrorCode.OPERATION_NOT_FOUND, "Not found.")


def rate_limited(retry_after_seconds: int) -> AssignmentError:
    return AssignmentError(
        429,
        MatchmakingErrorCode.RATE_LIMITED,
        "Too many requests. Try again shortly.",
        retry_after_seconds=retry_after_seconds,
    )


def daily_limit_reached(now: datetime) -> AssignmentError:
    """429 until the next UTC midnight (the daily counters are per UTC day)."""
    moment = now.astimezone(UTC)
    midnight = (moment + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    retry = max(1, int((midnight - moment).total_seconds()))
    return AssignmentError(
        429,
        MatchmakingErrorCode.DAILY_LIMIT_REACHED,
        "The daily evaluation limit was reached.",
        retry_after_seconds=retry,
    )
