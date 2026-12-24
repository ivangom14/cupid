"""Expected failures of the reputation use cases (problem+json with `code`)."""

from cupid_api.modules.reputation.presentation.schemas import ReputationErrorCode as C


class ReputationError(Exception):
    def __init__(
        self, status: int, code: C, detail: str, *, retry_after_seconds: int | None = None
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_seconds = retry_after_seconds


def cupid_role_required() -> ReputationError:
    return ReputationError(403, C.CUPID_ROLE_REQUIRED, "The Cupid role is required.")


def cupid_not_found() -> ReputationError:
    return ReputationError(404, C.CUPID_NOT_FOUND, "Not found.")


def match_not_found() -> ReputationError:
    return ReputationError(404, C.MATCH_NOT_FOUND, "Not found.")


def match_unavailable() -> ReputationError:
    return ReputationError(410, C.MATCH_UNAVAILABLE, "This connection is no longer available.")


def invalid_cursor() -> ReputationError:
    return ReputationError(422, C.INVALID_CURSOR, "Invalid cursor.")


def rate_limited(retry_after: int) -> ReputationError:
    return ReputationError(
        429, C.RATE_LIMITED, "Too many requests.", retry_after_seconds=retry_after
    )


def reward_not_found() -> ReputationError:
    return ReputationError(404, C.REWARD_NOT_FOUND, "Not found.")
