"""Reward catalog `rewards-2` and its pure rules (Phase 11, ADR 0026).

`rewards-2` (R3) only renames three rewards and the copy that mentioned the old names, so that
levels, seals and rewards never share a name; ids, kinds, durations and conditions are those of
`rewards-1`.

The ONE file to edit to add a reward: give it a NEW stable id, a category, a kind, a benefit, an
icon from the app's set (unknown icons fall back to a generic one), Spanish copy and its
conditions over what Phase 10 already computes (level and badges). Never rename or reuse an id.

Rules (ADR 0026 §2-§4):
* Rewards depend ONLY on the reputation of Phase 10 (current level, earned badges). No reward
  reads votes, Flechazos, recommendations, messages, time online or any raw activity, and there
  is no second score.
* Unlocking is done by the backend inside the Cupid's recalculation (same advisory lock and
  transaction), once per `(cupid, reward, occurrence)` (`UNIQUE`). A revoked grant is never
  granted again automatically.
* `permanent` rewards stay when the level or the score varies; only a traceable revocation (fraud
  or technical error, or the automatic one when a badge they depend on is revoked for fraud)
  takes them back. `conditional` ones are active only while their level holds (Phase 10's
  hysteresis already absorbs one-off variations). `temporary` ones last a fixed UTC window that
  never pauses and is never extended by stacking.
* No money, points, transfers or purchases: nothing here can be bought, gifted or exchanged.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from cupid_api.modules.reputation.domain.vocabulary import LevelId

CATALOG_VERSION = "rewards-2"
ONCE = "once"


class RewardCategory(StrEnum):
    RECOGNITION = "recognition"  # visual marks on the public Cupid card
    VISIBILITY = "visibility"  # bounded presence in the «Descubrir Cupidos» spaces
    MILESTONE = "milestone"  # sustained quality milestones


class RewardKind(StrEnum):
    PERMANENT = "permanent"  # kept once unlocked (only revocation removes it)
    CONDITIONAL = "conditional"  # active only while its level holds
    TEMPORARY = "temporary"  # a fixed window in UTC


class Benefit(StrEnum):
    """What a reward gives. Public marks only show where the Cupid chose to be public."""

    PUBLIC_FRAME = "public_frame"  # a frame around the monogram of the public card
    PUBLIC_SEAL = "public_seal"  # the «De confianza» seal on the public card
    PUBLIC_RIBBON = "public_ribbon"  # the «Calidad sostenida» ribbon on the public card
    SPOTLIGHT_FEATURED = "spotlight_featured"  # eligible for «En temporada» (Descubrir)
    SPOTLIGHT_RISING = "spotlight_rising"  # eligible for «Promesas» (Descubrir)


PUBLIC_MARKS: frozenset[Benefit] = frozenset(
    {Benefit.PUBLIC_FRAME, Benefit.PUBLIC_SEAL, Benefit.PUBLIC_RIBBON}
)


class RewardState(StrEnum):
    """Lifecycle as seen by the Cupid (computed on read; only the grant row is stored)."""

    LOCKED = "locked"  # requirements not met
    AVAILABLE = "available"  # requirements met, the next recalculation will unlock it
    UNLOCKED = "unlocked"  # permanent reward obtained
    ACTIVE = "active"  # temporary window running, or conditional reward whose level holds
    INACTIVE = "inactive"  # conditional reward whose level no longer holds (comes back with it)
    PAUSED = "paused"  # the account has a measure that freezes reputation (Phase 8)
    EXPIRED = "expired"  # temporary window over
    REVOKED = "revoked"  # taken back (fraud or technical error); never re-granted automatically


class RewardRevokeReason(StrEnum):
    FRAUD_CONFIRMED = "fraud_confirmed"  # operator, after a confirmed fraud
    TECHNICAL_ERROR = "technical_error"  # operator, a granting bug
    BADGE_REVOKED = "badge_revoked"  # automatic: a badge it depends on was revoked for fraud


class PublicRevokeReason(StrEnum):
    """The only thing the Cupid learns about a revocation (no security detail)."""

    INTEGRITY_REVIEW = "integrity_review"
    TECHNICAL_ERROR = "technical_error"


def public_reason(reason: RewardRevokeReason) -> PublicRevokeReason:
    if reason == RewardRevokeReason.TECHNICAL_ERROR:
        return PublicRevokeReason.TECHNICAL_ERROR
    return PublicRevokeReason.INTEGRITY_REVIEW


class RequirementKind(StrEnum):
    MIN_LEVEL = "min_level"  # current level at least
    MAX_LEVEL = "max_level"  # current level at most (newcomer rewards)
    BADGE = "badge"  # a non-revoked badge of `badges-1`


@dataclass(frozen=True, slots=True)
class RewardRequirement:
    kind: RequirementKind
    level: LevelId | None = None
    badge: str | None = None


@dataclass(frozen=True, slots=True)
class RewardDefinition:
    id: str
    category: RewardCategory
    kind: RewardKind
    benefit: Benefit
    icon: str
    name: str
    description: str  # what it recognises
    benefit_text: str  # the concrete advantage, in words
    how_to: str  # conditions, in words
    requires: tuple[RewardRequirement, ...]
    duration_days: int | None = None  # temporary only
    per_level: bool = False  # repeatable once per level reached (occurrence `level-N`)

    @property
    def repeatable(self) -> bool:
        return self.per_level


def _lvl(level: LevelId) -> RewardRequirement:
    return RewardRequirement(RequirementKind.MIN_LEVEL, level=level)


def _badge(badge: str) -> RewardRequirement:
    return RewardRequirement(RequirementKind.BADGE, badge=badge)


CATALOG: tuple[RewardDefinition, ...] = (
    RewardDefinition(
        "featured_frame",
        RewardCategory.RECOGNITION,
        RewardKind.PERMANENT,
        Benefit.PUBLIC_FRAME,
        "sparkles",
        "Marco de nivel",
        "Llegaste al nivel Cupido destacado gracias a recomendaciones que acaban en conexiones.",
        "Un marco especial alrededor de tu inicial en tu tarjeta pública de Cupido.",
        "Alcanza el nivel Cupido destacado.",
        (_lvl(LevelId.NOTABLE),),
    ),
    RewardDefinition(
        "trusted_seal",
        RewardCategory.RECOGNITION,
        RewardKind.CONDITIONAL,
        Benefit.PUBLIC_SEAL,
        "shield-checkmark",
        "Sello de confianza",
        "Tu trayectoria te sitúa entre los Cupidos de confianza de la comunidad.",
        "El sello «De confianza» en tu tarjeta pública mientras mantengas el nivel.",
        "Alcanza y mantén el nivel Cupido de confianza.",
        (_lvl(LevelId.TRUSTED),),
    ),
    RewardDefinition(
        "level_spotlight",
        RewardCategory.VISIBILITY,
        RewardKind.TEMPORARY,
        Benefit.SPOTLIGHT_FEATURED,
        "star",
        "Temporada en Descubrir",
        "Cada nivel nuevo a partir de Cupido destacado te da una temporada de visibilidad.",
        "Durante 30 días puedes aparecer, por turnos con otros Cupidos, en «Descubrir»"
        " si activas «Aparecer en Descubrir Cupidos».",
        "Sube a un nivel nuevo desde Cupido destacado en adelante (una vez por nivel).",
        (_lvl(LevelId.NOTABLE),),
        duration_days=30,
        per_level=True,
    ),
    RewardDefinition(
        "rising_spotlight",
        RewardCategory.VISIBILITY,
        RewardKind.TEMPORARY,
        Benefit.SPOTLIGHT_RISING,
        "trending-up",
        "Promesa de Cupido",
        "Acertaste desde tus primeras recomendaciones.",
        "Durante 14 días puedes aparecer, por turnos, entre las promesas de «Descubrir»"
        " si activas «Aparecer en Descubrir Cupidos».",
        "Consigue la insignia «Buen ojo» antes de pasar del nivel Cupido destacado.",
        (_badge("good_eye"), RewardRequirement(RequirementKind.MAX_LEVEL, level=LevelId.NOTABLE)),
        duration_days=14,
    ),
    RewardDefinition(
        "sustained_quality",
        RewardCategory.MILESTONE,
        RewardKind.PERMANENT,
        Benefit.PUBLIC_RIBBON,
        "ribbon",
        "Calidad sostenida",
        "Mantuviste una calidad alta durante una temporada larga.",
        "La cinta «Calidad sostenida» en tu tarjeta pública.",
        "Consigue las insignias «Trayectoria» y «Cupido certero».",
        (_badge("trajectory"), _badge("sharp")),
    ),
)

BY_ID: dict[str, RewardDefinition] = {r.id: r for r in CATALOG}


def validate_catalog(catalog: tuple[RewardDefinition, ...] = CATALOG) -> None:
    from cupid_api.modules.reputation.domain.badges import BY_ID as BADGES

    ids = [r.id for r in catalog]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicated reward id")
    for r in catalog:
        temporary = r.kind == RewardKind.TEMPORARY
        checks = [
            r.id.replace("_", "").isalnum() and r.id == r.id.lower(),
            bool(r.name and r.description and r.benefit_text and r.how_to and r.requires),
            temporary == (r.duration_days is not None),
            r.duration_days is None or 1 <= r.duration_days <= 90,
            not r.per_level or any(q.kind == RequirementKind.MIN_LEVEL for q in r.requires),
            all(q.badge in BADGES for q in r.requires if q.kind == RequirementKind.BADGE),
            all(q.level is not None for q in r.requires if q.kind != RequirementKind.BADGE),
            (r.benefit in PUBLIC_MARKS) == (r.category != RewardCategory.VISIBILITY),
        ]
        if not all(checks):
            raise ValueError(f"invalid reward {r.id!r}")


def requirement_met(req: RewardRequirement, level: LevelId, badges: frozenset[str]) -> bool:
    if req.kind == RequirementKind.MIN_LEVEL:
        return req.level is not None and level >= req.level
    if req.kind == RequirementKind.MAX_LEVEL:
        return req.level is not None and level <= req.level
    return req.badge in badges


def conditions_met(reward: RewardDefinition, level: LevelId, badges: frozenset[str]) -> bool:
    return all(requirement_met(q, level, badges) for q in reward.requires)


def occurrence_of(reward: RewardDefinition, level: LevelId) -> str:
    return f"level-{int(level)}" if reward.per_level else ONCE


@dataclass(frozen=True, slots=True)
class GrantPlan:
    reward_id: str
    occurrence: str
    starts_at: datetime | None
    ends_at: datetime | None


@dataclass(frozen=True, slots=True)
class ExistingGrant:
    reward_id: str
    occurrence: str
    revoked: bool


def _highest_rewarded(reward_id: str, existing: frozenset[tuple[str, str]]) -> int:
    levels = [int(o.removeprefix("level-")) for r, o in existing if r == reward_id]
    return max(levels, default=0)


def grants_due(
    *,
    level: LevelId,
    badges: frozenset[str],
    existing: frozenset[tuple[str, str]],
    now: datetime,
    frozen: bool,
    in_fraud_cooldown: bool,
) -> list[GrantPlan]:
    """Grants to insert now (idempotent: whatever already exists, revoked included, is skipped).

    Nothing is granted while frozen (Phase 8 measure) or during the cooldown after a revocation
    for fraud. A per-level reward is granted only for the CURRENT level: jumping two levels gives
    one window, and losing and regaining a level, or falling back to a level passed over, gives
    none (no oscillation farming): only a level above every one already rewarded opens a window.
    """
    if frozen or in_fraud_cooldown:
        return []
    out: list[GrantPlan] = []
    for reward in CATALOG:
        if not conditions_met(reward, level, badges):
            continue
        occurrence = occurrence_of(reward, level)
        if (reward.id, occurrence) in existing:
            continue
        if reward.per_level and _highest_rewarded(reward.id, existing) >= int(level):
            continue  # after a jump, a later demotion never opens a window for a passed level
        ends = now + timedelta(days=reward.duration_days) if reward.duration_days else None
        starts = now if ends is not None else None
        out.append(GrantPlan(reward.id, occurrence, starts, ends))
    return out


def revocations_due(
    *, revoked_badges: frozenset[str], grants: list[ExistingGrant]
) -> list[ExistingGrant]:
    """Grants that depend on a badge revoked for fraud (automatic `badge_revoked`)."""
    out: list[ExistingGrant] = []
    for grant in grants:
        reward = BY_ID.get(grant.reward_id)
        if reward is None or grant.revoked:
            continue
        needs = {q.badge for q in reward.requires if q.kind == RequirementKind.BADGE}
        if needs & revoked_badges:
            out.append(grant)
    return out


def state_of(
    reward: RewardDefinition,
    *,
    granted: bool,
    revoked: bool,
    ends_at: datetime | None,
    level: LevelId,
    badges: frozenset[str],
    paused: bool,
    now: datetime,
) -> RewardState:
    """The state of the Cupid's most relevant grant of `reward` (or of no grant)."""
    if not granted:
        if conditions_met(reward, level, badges) and not paused:
            return RewardState.AVAILABLE
        return RewardState.LOCKED
    if revoked:
        return RewardState.REVOKED
    if reward.kind == RewardKind.TEMPORARY:
        if ends_at is not None and ends_at <= now:
            return RewardState.EXPIRED
        return RewardState.PAUSED if paused else RewardState.ACTIVE
    if reward.kind == RewardKind.CONDITIONAL:
        if paused:
            return RewardState.PAUSED
        return RewardState.ACTIVE if conditions_met(reward, level, badges) else RewardState.INACTIVE
    return RewardState.PAUSED if paused else RewardState.UNLOCKED


def public_marks(
    grants: list[tuple[str, bool, datetime | None]],
    *,
    level: LevelId,
    badges: frozenset[str],
    now: datetime,
) -> list[Benefit]:
    """Marks shown on a public card from `(reward_id, revoked, ends_at)` grants, catalog order.
    Paused (frozen) Cupids are never public, so pausing needs no case here."""
    held: set[Benefit] = set()
    for reward_id, revoked, ends_at in grants:
        reward = BY_ID.get(reward_id)
        if reward is None or revoked or reward.benefit not in PUBLIC_MARKS:
            continue
        state = state_of(
            reward,
            granted=True,
            revoked=False,
            ends_at=ends_at,
            level=level,
            badges=badges,
            paused=False,
            now=now,
        )
        if state in (RewardState.UNLOCKED, RewardState.ACTIVE):
            held.add(reward.benefit)
    order = [r.benefit for r in CATALOG]
    return sorted(held, key=order.index)


validate_catalog()
