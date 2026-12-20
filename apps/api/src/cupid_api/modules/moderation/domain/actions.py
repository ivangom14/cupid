# ruff: noqa: E501  (user-facing Spanish notice texts)
"""Measures: kind → restriction, durations and permissions (ADR 0022 §7). Pure."""

from dataclasses import dataclass
from datetime import timedelta

from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.domain.vocabulary import ActionKind
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind

K = ActionKind

RESTRICTION_OF: dict[ActionKind, RestrictionKind] = {
    K.RESTRICT_PUBLISH: RestrictionKind.PUBLISH,
    K.RESTRICT_EVALUATE: RestrictionKind.EVALUATE,
    K.RESTRICT_DISCOVER: RestrictionKind.DISCOVER,
    K.RESTRICT_CONTACT: RestrictionKind.CONTACT,
    K.SUSPENSION_TEMPORARY: RestrictionKind.SUSPENSION,
    K.SUSPENSION_INDEFINITE: RestrictionKind.SUSPENSION,
    K.PERMANENT_DISABLE: RestrictionKind.SUSPENSION,
}
ONE_SHOT = frozenset({K.NO_VIOLATION, K.WARNING, K.CORRECTION_REQUEST, K.CONTENT_REMOVAL})

MODERATOR_SUSPENSION_MAX_HOURS = 7 * 24
MODERATOR_RESTRICTION_MAX_HOURS = 30 * 24
SUSPENSION_MAX_HOURS = 365 * 24
PREVENTIVE_MAX_HOURS = 72
REVOKE_OWN_WINDOW = timedelta(hours=24)
APPEAL_WINDOW_ONE_SHOT = timedelta(days=30)

REMOVABLE_FIELDS = frozenset({"first_name", "bio", "occupation"})  # + "answer:<question id>"


@dataclass(frozen=True)
class ActionRequirement:
    permission: str
    high_impact: bool  # needs a recent sign-in


def is_restriction(kind: ActionKind) -> bool:
    return kind in RESTRICTION_OF


def check_duration(kind: ActionKind, hours: int | None, *, preventive: bool) -> str | None:
    """None when valid, else a stable reason code."""
    if preventive:
        if kind != K.RESTRICT_CONTACT:
            return "preventive_kind"
        if hours is None or not 1 <= hours <= PREVENTIVE_MAX_HOURS:
            return "preventive_duration"
        return None
    if kind in ONE_SHOT or kind in (K.SUSPENSION_INDEFINITE, K.PERMANENT_DISABLE):
        return None if hours is None else "duration_not_allowed"
    if kind == K.SUSPENSION_TEMPORARY:
        if hours is None or not 1 <= hours <= SUSPENSION_MAX_HOURS:
            return "duration_required"
        return None
    # restrict_*: a duration (hours) or none = until revoked (supervisors only, see requirement)
    if hours is not None and not 1 <= hours <= SUSPENSION_MAX_HOURS:
        return "duration_range"
    return None


def requirement(kind: ActionKind, hours: int | None, *, preventive: bool) -> ActionRequirement:
    """Permission a measure needs and whether it counts as high impact (recent sign-in)."""
    if preventive:
        return ActionRequirement(perm.ACTION_APPLY, False)
    if kind in (K.SUSPENSION_INDEFINITE, K.PERMANENT_DISABLE):
        return ActionRequirement(perm.ACTION_APPLY_HIGH, True)
    if kind == K.SUSPENSION_TEMPORARY:
        high = hours is None or hours > MODERATOR_SUSPENSION_MAX_HOURS
        return ActionRequirement(perm.ACTION_APPLY_HIGH if high else perm.ACTION_APPLY, high)
    if kind in RESTRICTION_OF:
        unbounded = hours is None or hours > MODERATOR_RESTRICTION_MAX_HOURS
        return ActionRequirement(perm.ACTION_APPLY_HIGH if unbounded else perm.ACTION_APPLY, False)
    return ActionRequirement(perm.ACTION_APPLY, False)


def parse_field(field: str) -> str | None:
    """Normalised removable profile field (`first_name|bio|occupation|answer:<id>`) or None."""
    if field in REMOVABLE_FIELDS:
        return field
    if field.startswith("answer:") and 8 <= len(field) <= 60:
        return field
    return None


NOTICE_TEXT: dict[ActionKind, str] = {
    K.NO_VIOLATION: "",
    K.WARNING: "Hemos revisado tu actividad y te enviamos un aviso por no respetar las normas de la comunidad.",
    K.CORRECTION_REQUEST: "Te pedimos que corrijas parte de tu perfil para cumplir las normas de la comunidad.",
    K.CONTENT_REMOVAL: "Hemos retirado un contenido de tu perfil por no cumplir las normas de la comunidad.",
    K.RESTRICT_PUBLISH: "No puedes cambiar los textos ni las fotos públicas de tu perfil durante un tiempo.",
    K.RESTRICT_EVALUATE: "No puedes actuar como Cupido durante un tiempo.",
    K.RESTRICT_DISCOVER: "Tu perfil no se propone a otras personas durante un tiempo.",
    K.RESTRICT_CONTACT: "No puedes responder a recomendaciones ni contactar con otras personas durante un tiempo.",
    K.SUSPENSION_TEMPORARY: "Tu cuenta está suspendida temporalmente.",
    K.SUSPENSION_INDEFINITE: "Tu cuenta está suspendida.",
    K.PERMANENT_DISABLE: "Tu cuenta ha sido desactivada de forma definitiva.",
}
