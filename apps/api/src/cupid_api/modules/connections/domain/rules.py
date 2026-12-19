"""Pure rules of the connection state machines (ADR 0019 §4, ADR 0020 §1-§5). No database.

Shared opportunity: `open` -> `matched` | `closed(expired|declined|invalidated)` (both terminal).
Individual participation: `pending` -> `interested` | `declined`; back to `pending` only through
an allowed reversal (undo / withdraw / recover). None of these functions ever looks at the OTHER
participant except `both_interested` (the match condition) and the close-reason helpers, which run
when the shared state changes for both people at once.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from cupid_api.modules.connections.domain.policy import RecommendationPolicy


class OpportunityStatus(StrEnum):
    OPEN = "open"
    MATCHED = "matched"
    CLOSED = "closed"


class CloseReason(StrEnum):
    EXPIRED = "expired"
    DECLINED = "declined"  # expired/invalidated while a decline was in force (decline memory)
    INVALIDATED = "invalidated"


class ParticipantState(StrEnum):
    PENDING = "pending"
    INTERESTED = "interested"
    DECLINED = "declined"


class Decision(StrEnum):
    INTERESTED = "interested"  # «Me interesa» (never a match by itself)
    DECLINED = "declined"  # «Descartar» (private; never shown to the other person)


class RevertKind(StrEnum):
    UNDO = "undo"  # the latest own decision, within the undo window
    WITHDRAW = "withdraw"  # interested -> pending, any time while open
    RECOVER = "recover"  # declined -> pending, outside the window, limited


class MatchStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"
    RESTRICTED = "restricted"  # reserved for Phase 8
    UNAVAILABLE = "unavailable"  # account deleted


class MatchEndReason(StrEnum):
    ENDED_BY_PARTICIPANT = "ended_by_participant"
    CONSENT_WITHDRAWN = "consent_withdrawn"
    ACCOUNT_DELETED = "account_deleted"
    SAFETY = "safety"
    OPERATOR = "operator"


class PairLock(StrEnum):
    RECOMMENDED = "recommended"
    MATCHED = "matched"
    DECLINED = "declined"


class DecideOutcome(StrEnum):
    RECORDED = "recorded"
    REPLAYED = "replayed"  # the same decision is already in force
    CONFLICT = "conflict"  # a different decision is in force: revert it first


class RevertDenial(StrEnum):
    WRONG_STATE = "wrong_state"  # nothing to revert for this kind
    NOT_LATEST = "not_latest"
    WINDOW_PASSED = "window_passed"
    LIMIT_REACHED = "limit_reached"


def decide(current: ParticipantState, decision: Decision) -> DecideOutcome:
    if current == ParticipantState.PENDING:
        return DecideOutcome.RECORDED
    if current.value == decision.value:
        return DecideOutcome.REPLAYED
    return DecideOutcome.CONFLICT


@dataclass(frozen=True, slots=True)
class ParticipationView:
    """What the reversal rules may see: ONLY the caller's own participation."""

    state: ParticipantState
    decided_at: datetime | None
    reversals: int
    recoveries: int
    is_latest_decision: bool  # the caller's most recent decision among open opportunities


@dataclass(frozen=True, slots=True)
class RevertVerdict:
    allowed: bool
    denial: RevertDenial | None = None
    counts_as_recovery: bool = False


def _within_window(p: ParticipationView, now: datetime, policy: RecommendationPolicy) -> bool:
    return p.decided_at is not None and now - p.decided_at <= timedelta(
        seconds=policy.undo_window_seconds
    )


def can_revert(
    kind: RevertKind, p: ParticipationView, now: datetime, policy: RecommendationPolicy
) -> RevertVerdict:
    """Is this reversal allowed? Independent of the other person's state (no probing)."""
    if p.state == ParticipantState.PENDING:
        return RevertVerdict(False, RevertDenial.WRONG_STATE)
    if p.reversals >= policy.max_reversals_per_recommendation:
        return RevertVerdict(False, RevertDenial.LIMIT_REACHED)
    if kind == RevertKind.UNDO:
        if not p.is_latest_decision:
            return RevertVerdict(False, RevertDenial.NOT_LATEST)
        if not _within_window(p, now, policy):
            return RevertVerdict(False, RevertDenial.WINDOW_PASSED)
        return RevertVerdict(True)
    if kind == RevertKind.WITHDRAW:
        if p.state != ParticipantState.INTERESTED:
            return RevertVerdict(False, RevertDenial.WRONG_STATE)
        return RevertVerdict(True)
    # RECOVER
    if p.state != ParticipantState.DECLINED:
        return RevertVerdict(False, RevertDenial.WRONG_STATE)
    if p.is_latest_decision and _within_window(p, now, policy):
        return RevertVerdict(True)  # still an undo: does not spend the recovery allowance
    if p.recoveries >= policy.max_recoveries_per_recommendation:
        return RevertVerdict(False, RevertDenial.LIMIT_REACHED)
    return RevertVerdict(True, counts_as_recovery=True)


def both_interested(states: Iterable[ParticipantState]) -> bool:
    found = list(states)
    return len(found) == 2 and all(s == ParticipantState.INTERESTED for s in found)


def close_reason(base: CloseReason, states: Iterable[ParticipantState]) -> CloseReason:
    """`expired`/`invalidated` become `declined` when a decline is in force (decline memory)."""
    if any(s == ParticipantState.DECLINED for s in states):
        return CloseReason.DECLINED
    return base


def lock_after_close(reason: CloseReason) -> PairLock | None:
    """The pair lock left once an opportunity closes: only a decline is remembered."""
    return PairLock.DECLINED if reason == CloseReason.DECLINED else None


def expires_at(available_at: datetime, policy: RecommendationPolicy) -> datetime:
    return available_at + timedelta(days=policy.ttl_days)


# ------------------------------------------------------------------------------ delivery order
def wilson_lower(fits: int, n: int, z: float = 1.28) -> float:
    if n <= 0:
        return 0.0
    p = fits / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centre - margin) / denom)


@dataclass(frozen=True, slots=True)
class RankInput:
    support_fits: int
    support_valid_count: int
    sparks: int
    available_at: datetime
    expires_at: datetime


def rank_key(
    r: RankInput, now: datetime, policy: RecommendationPolicy
) -> tuple[int, int, int, float]:
    """Sort ASCENDING by this key (ADR 0019 §5). Never uses the other person's decision, whether
    they viewed it, or any signal derived from them: only the support snapshot, the shared
    sparks and the dates both participants share."""
    band = int(wilson_lower(r.support_fits, r.support_valid_count) * 10)  # 0..10
    soon = r.expires_at - now <= timedelta(hours=policy.expiring_soon_hours)
    return (-band, 0 if soon else 1, -min(r.sparks, 10), -r.available_at.timestamp())
