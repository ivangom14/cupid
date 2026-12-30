"""Central safety policy: the ONE place that answers «may these accounts interact here?» (ADR 0021).

Every module asks here instead of re-implementing checks: profiles, photos, matchmaking,
assignments, evaluations, recommendations, matches, and later chat, notifications and rewards.

- Batch functions: a constant number of queries for any number of accounts/pairs (no N+1).
- No cache: every answer reads PostgreSQL in the caller's transaction, so a block or a measure is
  effective from its commit on (a cache could keep an authorisation alive after a block).
- Expiry is evaluated at read time (`ends_at > now`): a late maintenance job never extends a
  measure.
- SQL fragments (`not_blocked`, `restricted_accounts`) let set-based queries (pair search,
  assignment selection, recommendation generation) filter in the database.
"""

import uuid
from collections.abc import Collection, Iterable
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import account_facts_many
from cupid_api.modules.identity.application.facts import same_cohort as identity_same_cohort
from cupid_api.modules.identity.application.facts import (
    test_account_ids as identity_test_account_ids,
)
from cupid_api.modules.safety.domain.policy import (
    COOLDOWN_CONTEXTS,
    DENIES,
    UNBLOCK_COOLDOWN,
    AccountSafety,
    RestrictionView,
    account_safety,
    cupid_member_allowed,
    pair_allowed,
)
from cupid_api.modules.safety.domain.vocabulary import (
    Capability,
    InteractionContext,
    RestrictionKind,
)
from cupid_api.modules.safety.infrastructure.models import AccountRestrictionModel, UserBlockModel

Pair = tuple[uuid.UUID, uuid.UUID]

_R = AccountRestrictionModel
_B = UserBlockModel


def _in_force(now: datetime) -> sa.ColumnElement[bool]:
    return sa.and_(
        _R.status == "active",
        _R.starts_at <= now,
        sa.or_(_R.ends_at.is_(None), _R.ends_at > now),
    )


async def safety_of_many(
    session: AsyncSession, ids: Collection[uuid.UUID], now: datetime
) -> dict[uuid.UUID, AccountSafety]:
    """Effective safety state per account (one query). Accounts without measures are absent from
    the database but present in the result (unrestricted)."""
    wanted = list(set(ids))
    views: dict[uuid.UUID, list[RestrictionView]] = {i: [] for i in wanted}
    if wanted:
        rows = await session.execute(
            sa.select(_R.account_id, _R.kind, _R.starts_at, _R.ends_at).where(
                _R.account_id.in_(wanted), _in_force(now)
            )
        )
        for account_id, kind, starts_at, ends_at in rows.all():
            views[account_id].append(RestrictionView(RestrictionKind(kind), starts_at, ends_at))
    return {i: account_safety(v, now) for i, v in views.items()}


async def safety_of(session: AsyncSession, account_id: uuid.UUID, now: datetime) -> AccountSafety:
    return (await safety_of_many(session, [account_id], now))[account_id]


def _block_predicate(
    a: sa.ColumnElement[uuid.UUID] | uuid.UUID,
    b: sa.ColumnElement[uuid.UUID] | uuid.UUID,
    now: datetime,
    *,
    cooldown: bool,
) -> sa.ColumnElement[bool]:
    live = _B.status == "active"
    if cooldown:
        live = sa.or_(live, _B.lifted_at > now - UNBLOCK_COOLDOWN)
    return sa.and_(
        live,
        sa.or_(
            sa.and_(_B.blocker_id == a, _B.blocked_id == b),
            sa.and_(_B.blocker_id == b, _B.blocked_id == a),
        ),
    )


def not_blocked(
    a: sa.ColumnElement[uuid.UUID],
    b: sa.ColumnElement[uuid.UUID],
    now: datetime,
    *,
    context: InteractionContext,
) -> sa.ColumnElement[bool]:
    """`NOT EXISTS` clause for set-based queries: no block either way between the two columns
    (lifted blocks still count during the cool-down in proposal contexts). Index-backed by
    `uq_user_blocks_active` / `ix_user_blocks_blocked`."""
    return ~sa.exists().where(_block_predicate(a, b, now, cooldown=context in COOLDOWN_CONTEXTS))


def same_cohort(a: sa.ColumnElement[uuid.UUID], b: uuid.UUID) -> sa.ColumnElement[bool]:
    """SQL fragment: `a` is in the same cohort (controlled test / real) as account `b` (ADR 0032).
    Set-based queries use it next to `not_blocked`, so cohorts never mix in the database either."""
    return identity_same_cohort(a, b)


async def test_accounts_among(session: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    """Which of `ids` are controlled test accounts (one query; ADR 0032)."""
    if not ids:
        return set()
    sub = identity_test_account_ids().subquery()
    rows = await session.scalars(sa.select(sub.c.id).where(sub.c.id.in_(list(set(ids)))))
    return set(rows.all())


def restricted_accounts(capability: Capability, now: datetime) -> sa.Select[Any]:
    """Ids of accounts that currently lack `capability` (embed with `NOT IN` / `NOT EXISTS`)."""
    kinds = [k.value for k, denied in DENIES.items() if capability in denied]
    return sa.select(_R.account_id).where(_R.kind.in_(kinds), _in_force(now))


def blocked_with_select(account_id: uuid.UUID) -> sa.CompoundSelect[Any]:
    """Accounts with an ACTIVE block either way with `account_id` (for exclusion in SQL)."""
    return sa.union(
        sa.select(_B.blocked_id).where(_B.blocker_id == account_id, _B.status == "active"),
        sa.select(_B.blocker_id).where(_B.blocked_id == account_id, _B.status == "active"),
    )


async def blocked_pairs(
    session: AsyncSession,
    pairs: Iterable[Pair],
    now: datetime,
    *,
    context: InteractionContext = InteractionContext.MATCH,
) -> set[frozenset[uuid.UUID]]:
    """Which of the given unordered pairs have a block either way (one query)."""
    wanted = {frozenset(p) for p in pairs if p[0] != p[1]}
    if not wanted:
        return set()
    members = sorted({m for p in wanted for m in p})
    live = _B.status == "active"
    if context in COOLDOWN_CONTEXTS:
        live = sa.or_(live, _B.lifted_at > now - UNBLOCK_COOLDOWN)
    rows = await session.execute(
        sa.select(_B.blocker_id, _B.blocked_id).where(
            live, _B.blocker_id.in_(members), _B.blocked_id.in_(members)
        )
    )
    found = {frozenset((x, y)) for x, y in rows.all()}
    return found & wanted


async def is_blocked(
    session: AsyncSession,
    a: uuid.UUID,
    b: uuid.UUID,
    now: datetime,
    *,
    context: InteractionContext = InteractionContext.MATCH,
) -> bool:
    return bool(await blocked_pairs(session, [(a, b)], now, context=context))


async def authorize_pairs(
    session: AsyncSession,
    pairs: Collection[Pair],
    context: InteractionContext,
    now: datetime,
) -> dict[Pair, bool]:
    """Symmetric interaction verdict per (a, b): both accounts ACTIVE, no block either way, both
    hold the context's capabilities. Three queries for any number of pairs."""
    wanted = list(dict.fromkeys(pairs))
    ids = {m for p in wanted for m in p}
    facts = await account_facts_many(session, ids)
    safety = await safety_of_many(session, ids, now)
    blocked = await blocked_pairs(session, wanted, now, context=context)
    out: dict[Pair, bool] = {}
    for a, b in wanted:
        fa, fb = facts.get(a), facts.get(b)
        out[(a, b)] = (
            a != b
            and fa is not None
            and fb is not None
            and fa.active
            and fb.active
            # Phase 14 (ADR 0032): controlled test accounts and real people never interact.
            and fa.test_account == fb.test_account
            and pair_allowed(context, safety[a], safety[b], blocked=frozenset((a, b)) in blocked)
        )
    return out


async def authorize_pair(
    session: AsyncSession, a: uuid.UUID, b: uuid.UUID, context: InteractionContext, now: datetime
) -> bool:
    return (await authorize_pairs(session, [(a, b)], context, now))[(a, b)]


async def authorize_cupid_members(
    session: AsyncSession,
    cupid_id: uuid.UUID,
    members: Collection[uuid.UUID],
    now: datetime,
) -> dict[uuid.UUID, bool]:
    """May this Cupido see/evaluate each member? (not blocked either way, Cupido may evaluate,
    member discoverable and active)."""
    ids = set(members) | {cupid_id}
    facts = await account_facts_many(session, ids)
    safety = await safety_of_many(session, ids, now)
    blocked = await blocked_pairs(
        session, [(cupid_id, m) for m in members], now, context=InteractionContext.ASSIGNMENT
    )
    cupid = facts.get(cupid_id)
    cupid_ok = cupid is not None and cupid.active
    out: dict[uuid.UUID, bool] = {}
    for m in members:
        fm = facts.get(m)
        out[m] = (
            cupid_ok
            and m != cupid_id
            and fm is not None
            and fm.active
            # Phase 14 (ADR 0032): a Cupido only sees people of its own cohort (test / real).
            and cupid is not None
            and fm.test_account == cupid.test_account
            and cupid_member_allowed(
                safety[cupid_id], safety[m], blocked=frozenset((cupid_id, m)) in blocked
            )
        )
    return out


async def has_capability(
    session: AsyncSession, account_id: uuid.UUID, capability: Capability, now: datetime
) -> bool:
    return (await safety_of(session, account_id, now)).allows(capability)
