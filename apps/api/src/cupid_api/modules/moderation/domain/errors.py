"""Expected moderation failures (mapped to problem+json with `code` by `presentation.errors`).

Messages are generic: nothing reveals who reported whom, or that a report exists.
"""

from enum import StrEnum
from typing import Any


class ModerationErrorCode(StrEnum):
    INVALID_REPORT_CATEGORY = "invalid_report_category"
    RATE_LIMITED = "rate_limited"
    CASE_NOT_FOUND = "case_not_found"
    ACTION_NOT_FOUND = "action_not_found"
    APPEAL_NOT_FOUND = "appeal_not_found"
    EVIDENCE_NOT_FOUND = "evidence_not_found"
    EVIDENCE_WITHHELD = "evidence_withheld"
    PHOTO_NOT_FOUND = "photo_not_found"
    ACCOUNT_NOT_FOUND = "account_not_found"
    MEASURE_NOT_FOUND = "measure_not_found"
    MEASURE_NOT_APPLICABLE = "measure_not_applicable"  # 410
    APPEAL_EXISTS = "appeal_exists"
    VERSION_CONFLICT = "version_conflict"
    INVALID_TRANSITION = "invalid_transition"
    DECISION_REQUIRED = "decision_required"
    INVALID_ACTION = "invalid_action"
    ACTION_NOT_PERMITTED = "action_not_permitted"
    NOT_REVOCABLE = "not_revocable"
    SUBJECT_UNAVAILABLE = "subject_unavailable"
    REVIEWER_CONFLICT = "reviewer_conflict"
    APPEAL_RESOLVED = "appeal_resolved"
    ADMIN_FORBIDDEN = "admin_forbidden"
    REAUTHENTICATION_REQUIRED = "reauthentication_required"
    ADMIN_MFA_REQUIRED = "admin_mfa_required"
    ADMIN_MFA_NOT_ENROLLED = "admin_mfa_not_enrolled"
    ADMIN_MFA_UNAVAILABLE = "admin_mfa_unavailable"  # 503: the secret cannot be decrypted
    INVALID_CODE = "invalid_code"
    MFA_LOCKED = "mfa_locked"
    INVALID_JUSTIFICATION = "invalid_justification"


class ModerationError(Exception):
    def __init__(
        self,
        status: int,
        code: ModerationErrorCode,
        detail: str,
        *,
        retry_after: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_seconds = retry_after
        self.extra = extra or {}


def _e(status: int, code: ModerationErrorCode, detail: str, **kw: Any) -> ModerationError:
    return ModerationError(status, code, detail, **kw)


def invalid_category() -> ModerationError:
    return _e(422, ModerationErrorCode.INVALID_REPORT_CATEGORY, "Invalid category for this target.")


def rate_limited(retry_after: int) -> ModerationError:
    return _e(429, ModerationErrorCode.RATE_LIMITED, "Too many requests.", retry_after=retry_after)


def case_not_found() -> ModerationError:
    return _e(404, ModerationErrorCode.CASE_NOT_FOUND, "Not found.")


def action_not_found() -> ModerationError:
    return _e(404, ModerationErrorCode.ACTION_NOT_FOUND, "Not found.")


def appeal_not_found() -> ModerationError:
    return _e(404, ModerationErrorCode.APPEAL_NOT_FOUND, "Not found.")


def evidence_not_found() -> ModerationError:
    return _e(404, ModerationErrorCode.EVIDENCE_NOT_FOUND, "Not found.")


def evidence_withheld() -> ModerationError:
    return _e(403, ModerationErrorCode.EVIDENCE_WITHHELD, "This content is never shown.")


def photo_not_found() -> ModerationError:
    return _e(404, ModerationErrorCode.PHOTO_NOT_FOUND, "Not found.")


def account_not_found() -> ModerationError:
    return _e(404, ModerationErrorCode.ACCOUNT_NOT_FOUND, "Not found.")


def measure_not_found() -> ModerationError:
    return _e(404, ModerationErrorCode.MEASURE_NOT_FOUND, "Not found.")


def measure_not_applicable() -> ModerationError:
    return _e(410, ModerationErrorCode.MEASURE_NOT_APPLICABLE, "This measure no longer applies.")


def appeal_exists() -> ModerationError:
    return _e(409, ModerationErrorCode.APPEAL_EXISTS, "This measure was already appealed.")


def version_conflict(current: int) -> ModerationError:
    return _e(
        409,
        ModerationErrorCode.VERSION_CONFLICT,
        "The case was updated elsewhere. Reload and try again.",
        extra={"currentVersion": current},
    )


def invalid_transition(source: str, target: str) -> ModerationError:
    return _e(
        409,
        ModerationErrorCode.INVALID_TRANSITION,
        "This transition is not allowed.",
        extra={"from": source, "to": target},
    )


def decision_required() -> ModerationError:
    return _e(
        409, ModerationErrorCode.DECISION_REQUIRED, "Record a decision before resolving the case."
    )


def invalid_action(detail: str = "Invalid measure.") -> ModerationError:
    return _e(422, ModerationErrorCode.INVALID_ACTION, detail)


def action_not_permitted() -> ModerationError:
    return _e(403, ModerationErrorCode.ACTION_NOT_PERMITTED, "Your role cannot apply this measure.")


def not_revocable() -> ModerationError:
    return _e(409, ModerationErrorCode.NOT_REVOCABLE, "This measure cannot be revoked.")


def subject_unavailable() -> ModerationError:
    return _e(409, ModerationErrorCode.SUBJECT_UNAVAILABLE, "The account is no longer available.")


def reviewer_conflict() -> ModerationError:
    return _e(
        403, ModerationErrorCode.REVIEWER_CONFLICT, "Another supervisor must review this appeal."
    )


def appeal_resolved() -> ModerationError:
    return _e(409, ModerationErrorCode.APPEAL_RESOLVED, "The appeal was already resolved.")


def admin_forbidden() -> ModerationError:
    return _e(403, ModerationErrorCode.ADMIN_FORBIDDEN, "Not allowed.")


def reauthentication_required() -> ModerationError:
    return _e(
        403,
        ModerationErrorCode.REAUTHENTICATION_REQUIRED,
        "Sign in again to perform this action.",
    )


def mfa_required() -> ModerationError:
    return _e(
        403,
        ModerationErrorCode.ADMIN_MFA_REQUIRED,
        "Verify your second factor to use the administrative API.",
    )


def mfa_not_enrolled() -> ModerationError:
    return _e(
        403,
        ModerationErrorCode.ADMIN_MFA_NOT_ENROLLED,
        "This account has no second factor enrolled.",
    )


def mfa_unavailable() -> ModerationError:
    return _e(503, ModerationErrorCode.ADMIN_MFA_UNAVAILABLE, "Second factor unavailable.")


def invalid_code() -> ModerationError:
    return _e(403, ModerationErrorCode.INVALID_CODE, "The code is not valid.")


def mfa_locked(retry_after: int) -> ModerationError:
    return _e(
        429,
        ModerationErrorCode.MFA_LOCKED,
        "Too many failed codes. Try again later.",
        retry_after=retry_after,
    )


def invalid_justification() -> ModerationError:
    return _e(
        422,
        ModerationErrorCode.INVALID_JUSTIFICATION,
        "An internal justification of 10 to 1000 characters is required.",
    )
