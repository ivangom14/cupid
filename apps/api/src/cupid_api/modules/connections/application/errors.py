"""Expected failures of the connection use cases (mapped to problem+json with `code`)."""

from uuid import UUID

from cupid_api.modules.connections.presentation.schemas import ConnectionErrorCode as C


class ConnectionError_(Exception):
    """Carries the HTTP status and public `code`; never personal data."""

    def __init__(
        self,
        status: int,
        code: C,
        detail: str,
        *,
        retry_after_seconds: int | None = None,
        match_id: UUID | None = None,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_seconds = retry_after_seconds
        self.match_id = match_id


def recommendation_not_found() -> ConnectionError_:
    """Unknown OR someone else's recommendation: the very same answer."""
    return ConnectionError_(404, C.RECOMMENDATION_NOT_FOUND, "Not found.")


def recommendation_expired() -> ConnectionError_:
    return ConnectionError_(410, C.RECOMMENDATION_EXPIRED, "This recommendation has expired.")


def recommendation_unavailable() -> ConnectionError_:
    return ConnectionError_(
        410, C.RECOMMENDATION_UNAVAILABLE, "This recommendation is no longer available."
    )


def decision_conflict() -> ConnectionError_:
    return ConnectionError_(
        409, C.DECISION_CONFLICT, "Another decision is recorded; undo it first."
    )


def undo_not_allowed() -> ConnectionError_:
    return ConnectionError_(409, C.UNDO_NOT_ALLOWED, "This decision can no longer be changed.")


def already_matched(match_id: UUID) -> ConnectionError_:
    return ConnectionError_(
        409,
        C.ALREADY_MATCHED,
        "You are already connected; end the connection instead.",
        match_id=match_id,
    )


def operation_id_reused() -> ConnectionError_:
    return ConnectionError_(
        409, C.OPERATION_ID_REUSED, "This operationId was used for another operation."
    )


def operation_not_found() -> ConnectionError_:
    return ConnectionError_(404, C.OPERATION_NOT_FOUND, "Not found.")


def match_not_found() -> ConnectionError_:
    """Unknown OR someone else's match: the very same answer."""
    return ConnectionError_(404, C.MATCH_NOT_FOUND, "Not found.")


def seeking_required() -> ConnectionError_:
    return ConnectionError_(403, C.SEEKING_REQUIRED, "Recommendations require «Busco pareja».")


def cupid_role_required() -> ConnectionError_:
    return ConnectionError_(403, C.CUPID_ROLE_REQUIRED, "The Cupid role is required.")


def rate_limited(retry: int) -> ConnectionError_:
    return ConnectionError_(
        429, C.RATE_LIMITED, "Too many requests. Try again shortly.", retry_after_seconds=retry
    )
