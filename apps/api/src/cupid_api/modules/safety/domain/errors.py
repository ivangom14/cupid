"""Expected safety failures (mapped to problem+json with `code` by `presentation.errors`).

Messages are generic on purpose: nothing says who blocked whom or why something disappeared.
"""

from enum import StrEnum


class SafetyErrorCode(StrEnum):
    TARGET_NOT_FOUND = "target_not_found"  # unknown, not yours, too old: always the same 404
    BLOCK_NOT_FOUND = "block_not_found"
    CANNOT_BLOCK_SELF = "cannot_block_self"
    ACCOUNT_SUSPENDED = "account_suspended"  # the caller's OWN state (403)
    CAPABILITY_RESTRICTED = "capability_restricted"  # the caller's OWN restriction (403)
    RATE_LIMITED = "rate_limited"


class SafetyError(Exception):
    def __init__(
        self, status: int, code: SafetyErrorCode, detail: str, *, retry_after: int | None = None
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_seconds = retry_after


def target_not_found() -> SafetyError:
    return SafetyError(404, SafetyErrorCode.TARGET_NOT_FOUND, "Not found.")


def block_not_found() -> SafetyError:
    return SafetyError(404, SafetyErrorCode.BLOCK_NOT_FOUND, "Not found.")


def account_suspended() -> SafetyError:
    return SafetyError(
        403, SafetyErrorCode.ACCOUNT_SUSPENDED, "This account is suspended. See your measures."
    )


def capability_restricted() -> SafetyError:
    return SafetyError(
        403,
        SafetyErrorCode.CAPABILITY_RESTRICTED,
        "This action is restricted for your account. See your measures.",
    )


def rate_limited(retry_after: int) -> SafetyError:
    return SafetyError(
        429, SafetyErrorCode.RATE_LIMITED, "Too many requests.", retry_after=retry_after
    )
