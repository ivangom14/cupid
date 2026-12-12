"""Errors of the assignment use cases. Mapped to problem+json by `presentation/errors.py`."""

from cupid_api.modules.matchmaking.presentation.schemas import MatchmakingErrorCode


class AssignmentError(Exception):
    """An expected failure with its HTTP status and public `code` (never carries personal data)."""

    def __init__(
        self,
        status: int,
        code: MatchmakingErrorCode,
        detail: str,
        *,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_seconds = retry_after_seconds


def not_found() -> AssignmentError:
    """Unknown OR someone else's assignment: the very same answer."""
    return AssignmentError(404, MatchmakingErrorCode.ASSIGNMENT_NOT_FOUND, "Not found.")


def expired() -> AssignmentError:
    return AssignmentError(
        410, MatchmakingErrorCode.ASSIGNMENT_EXPIRED, "This assignment has expired."
    )


def unavailable() -> AssignmentError:
    return AssignmentError(
        410, MatchmakingErrorCode.ASSIGNMENT_UNAVAILABLE, "This pair is no longer available."
    )


def cupid_role_required() -> AssignmentError:
    return AssignmentError(
        403, MatchmakingErrorCode.CUPID_ROLE_REQUIRED, "The Cupid role is required."
    )
