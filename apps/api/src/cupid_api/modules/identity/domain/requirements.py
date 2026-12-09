"""Pending account requirements (order: verify email, accept documents, declare age)."""

from collections.abc import Collection

from cupid_api.modules.identity.domain.documents import SIGNUP_REQUIRED
from cupid_api.modules.identity.domain.vocabulary import (
    AccountRequirement,
    AgeStatus,
    ConsentKind,
)


def compute_requirements(
    *,
    has_email: bool,
    email_verified: bool,
    age_status: AgeStatus,
    current_accepted: Collection[ConsentKind],
) -> list[AccountRequirement]:
    """`current_accepted`: kinds whose latest record is `accepted` at the current version."""
    pending: list[AccountRequirement] = []
    if has_email and not email_verified:
        pending.append(AccountRequirement.VERIFY_EMAIL)
    needed = list(SIGNUP_REQUIRED)
    if age_status != AgeStatus.UNDECLARED:
        needed.append(ConsentKind.ADULT_DECLARATION)
    if any(kind not in current_accepted for kind in needed):
        pending.append(AccountRequirement.ACCEPT_DOCUMENTS)
    if age_status == AgeStatus.UNDECLARED:
        pending.append(AccountRequirement.DECLARE_AGE)
    return pending
