"""Administrative roles → permissions (ADR 0022 §9). Pure table; grants live in the database and
are written only by the local CLI."""

from collections.abc import Iterable

from cupid_api.modules.moderation.domain.vocabulary import AdminRole

CASE_READ = "case.read"
CASE_READ_RESTRICTED = "case.read_restricted"
CASE_ASSIGN = "case.assign"
CASE_REASSIGN = "case.reassign"
CASE_TRANSITION = "case.transition"
CASE_REOPEN = "case.reopen"
CASE_NOTE = "case.note"
EVIDENCE_VIEW = "evidence.view"
ACTION_APPLY = "action.apply"
ACTION_APPLY_HIGH = "action.apply_high"
ACTION_REVOKE = "action.revoke"
ACTION_REVOKE_OWN = "action.revoke_own"
APPEAL_REVIEW = "appeal.review"
AUDIT_READ = "audit.read"
STATS_READ = "stats.read"
ACCOUNT_VIEW = "account.view"
PHOTO_REVIEW = "photo.review"

_MODERATOR = frozenset(
    {
        CASE_READ,
        CASE_ASSIGN,
        CASE_TRANSITION,
        CASE_NOTE,
        EVIDENCE_VIEW,
        ACTION_APPLY,
        ACTION_REVOKE_OWN,
        ACCOUNT_VIEW,
        PHOTO_REVIEW,
    }
)
_SUPERVISOR = _MODERATOR | frozenset(
    {
        CASE_READ_RESTRICTED,
        CASE_REASSIGN,
        CASE_REOPEN,
        ACTION_APPLY_HIGH,
        ACTION_REVOKE,
        APPEAL_REVIEW,
        STATS_READ,
        AUDIT_READ,
    }
)
# Technical administrator: operations visibility only (no case, evidence or account content).
_ADMIN = frozenset({AUDIT_READ, STATS_READ})

ROLE_PERMISSIONS: dict[AdminRole, frozenset[str]] = {
    AdminRole.MODERATOR: _MODERATOR,
    AdminRole.SUPERVISOR: _SUPERVISOR,
    AdminRole.ADMIN: _ADMIN,
}
ALL_PERMISSIONS = frozenset().union(*ROLE_PERMISSIONS.values())


def permissions_of(roles: Iterable[str]) -> frozenset[str]:
    out: set[str] = set()
    for role in roles:
        try:
            out |= ROLE_PERMISSIONS[AdminRole(role)]
        except (ValueError, KeyError):
            continue
    return frozenset(out)
