"""Pure rules of the central safety policy (ADR 0021 §3-§5). No I/O: unit-testable.

Precedence: safety always wins over support, affinity, preferences, exposure, rewards, reputation
and existing matches. Nobody escapes a measure through activity, reputation or support.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from cupid_api.modules.safety.domain.vocabulary import (
    Capability,
    InteractionContext,
    RestrictionKind,
)

ALL_CAPABILITIES: frozenset[Capability] = frozenset(Capability)

DENIES: dict[RestrictionKind, frozenset[Capability]] = {
    RestrictionKind.PUBLISH: frozenset({Capability.PUBLISH}),
    RestrictionKind.EVALUATE: frozenset({Capability.EVALUATE}),
    RestrictionKind.DISCOVER: frozenset({Capability.DISCOVER}),
    # Who cannot contact must not be offered to others either (no wasted decisions).
    RestrictionKind.CONTACT: frozenset({Capability.CONTACT, Capability.DISCOVER}),
    RestrictionKind.SUSPENSION: ALL_CAPABILITIES,
}

# Capability each side needs in each context (both members of the interaction).
REQUIRES: dict[InteractionContext, frozenset[Capability]] = {
    InteractionContext.PAIR_GENERATION: frozenset({Capability.DISCOVER}),
    InteractionContext.RECOMMENDATION: frozenset({Capability.DISCOVER}),
    InteractionContext.DECISION: frozenset({Capability.CONTACT}),
    InteractionContext.MATCH: frozenset({Capability.CONTACT}),
    InteractionContext.MATCH_PHOTO: frozenset({Capability.CONTACT}),
    InteractionContext.CHAT: frozenset({Capability.CONTACT}),
    InteractionContext.NOTIFICATION: frozenset(),
    InteractionContext.REWARD: frozenset(),
    InteractionContext.PROFILE_VIEW: frozenset(),
    # Cupido ↔ member: the Cupido needs EVALUATE, the member DISCOVER (asymmetric, see below).
    InteractionContext.ASSIGNMENT: frozenset(),
    InteractionContext.EVALUATION: frozenset(),
}

# A lifted block keeps excluding NEW pairs/recommendations for this long (ADR 0021 §6.3): an
# unblock never forces the other person back into a proposal straight away.
UNBLOCK_COOLDOWN = timedelta(days=90)

# Contexts where a lifted block in cool-down still counts (proposals); elsewhere only active ones.
COOLDOWN_CONTEXTS: frozenset[InteractionContext] = frozenset(
    {
        InteractionContext.PAIR_GENERATION,
        InteractionContext.RECOMMENDATION,
        InteractionContext.DECISION,
    }
)


@dataclass(frozen=True)
class RestrictionView:
    kind: RestrictionKind
    starts_at: datetime
    ends_at: datetime | None

    def in_force(self, now: datetime) -> bool:
        return self.starts_at <= now and (self.ends_at is None or self.ends_at > now)


@dataclass(frozen=True)
class AccountSafety:
    """Safety state of one account at one instant (expiry evaluated at read time)."""

    denied: frozenset[Capability] = field(default_factory=frozenset)
    suspended: bool = False

    def allows(self, capability: Capability) -> bool:
        return capability not in self.denied


UNRESTRICTED = AccountSafety()


def account_safety(restrictions: Iterable[RestrictionView], now: datetime) -> AccountSafety:
    """Union of every restriction in force: several simultaneous measures never cancel out."""
    denied: set[Capability] = set()
    suspended = False
    for r in restrictions:
        if not r.in_force(now):
            continue
        denied |= DENIES[r.kind]
        suspended = suspended or r.kind is RestrictionKind.SUSPENSION
    return AccountSafety(frozenset(denied), suspended)


def pair_allowed(
    context: InteractionContext, a: AccountSafety, b: AccountSafety, *, blocked: bool
) -> bool:
    """Symmetric interactions between two people (both need the context's capabilities)."""
    if blocked:
        return False
    needed = REQUIRES[context]
    return needed <= (ALL_CAPABILITIES - a.denied) and needed <= (ALL_CAPABILITIES - b.denied)


def cupid_member_allowed(cupid: AccountSafety, member: AccountSafety, *, blocked: bool) -> bool:
    """A Cupido may see/evaluate a member: not blocked either way, Cupido can evaluate, member is
    discoverable (a member under DISCOVER/CONTACT/suspension is never shown to Cupidos)."""
    return not blocked and cupid.allows(Capability.EVALUATE) and member.allows(Capability.DISCOVER)
