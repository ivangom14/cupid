"""Helpers of the reputation tests.

`outcome` writes the source facts of ONE recommendation directly (opportunity, participations,
valid `fit` vote referenced by `attr-1`, match, messages). It is a TEST FIXTURE to build long or
unusual histories cheaply; the integration tests use the real flows of `tests.connections`.
"""

import uuid
from datetime import datetime
from typing import Any

from cupid_api.modules.reputation.application.context import ReputationContext
from cupid_api.modules.reputation.application.processing import run_once
from cupid_api.modules.reputation.application.recompute import recompute_cupid
from cupid_api.modules.reputation.domain.policy import LevelRule, ReputationPolicy, with_overrides
from cupid_api.modules.reputation.domain.vocabulary import LevelId
from tests.matchmaking.helpers import Bed


def rep_ctx(bed: Bed) -> ReputationContext:
    ctx: ReputationContext = bed.h.app.state.reputation
    return ctx


async def account(bed: Bed) -> uuid.UUID:
    """A bare active account (a recommended person with no profile needed)."""
    account_id = uuid.uuid4()
    await bed.sql(
        "INSERT INTO accounts (id, email, status, age_status, birth_date, email_verified_at,"
        " age_declared_at) VALUES (:i, :e, 'active', 'declared', '1990-01-01', now(), now())",
        i=account_id,
        e=f"p-{account_id.hex}@example.com",
    )
    return account_id


async def cupid(bed: Bed, name: str = "Cira") -> uuid.UUID:
    """A ready Cupid profile (not seeking)."""
    bed.counter += 1
    return await bed.person(
        f"{name}{bed.counter}", first_name=name, seeking=False, index=False, genders=()
    )


async def outcome(
    bed: Bed,
    cupids: uuid.UUID | list[uuid.UUID],
    result: str = "match",
    *,
    low: uuid.UUID | None = None,
    high: uuid.UUID | None = None,
    at: datetime | None = None,
    messages: str = "",
) -> dict[str, Any]:
    """One recommendation: `match` | `declined` | `expired_unseen` | `invalidated` | `open`.
    `messages`: "" (none), "low" (only one side) or "both"."""
    members = sorted([low or await account(bed), high or await account(bed)])
    who = [cupids] if isinstance(cupids, uuid.UUID) else cupids
    moment = at or bed.now
    opp_id, match_id = uuid.uuid4(), uuid.uuid4()
    status = {"match": "matched", "open": "open"}.get(result, "closed")
    reason = {"declined": "declined", "expired_unseen": "expired", "invalidated": "invalidated"}
    await bed.sql(
        "INSERT INTO connection_opportunities (id, account_low, account_high, cycle, status,"
        " close_reason, rules_version, attribution_version, support_policy_version,"
        " support_valid_count, support_fits, supported_at, created_at, available_at, expires_at,"
        " closed_at, matched_at) VALUES (:i, :l, :h, 1, :s, :r, 'rec', 'attr-1', 'ev', 5, 5,"
        " :t, :t, :t, CAST(:t AS timestamptz) + interval '7 days', :c, :m)",
        i=opp_id,
        l=members[0],
        h=members[1],
        s=status,
        r=reason.get(result),
        t=moment,
        c=moment if status == "closed" else None,
        m=moment if status == "matched" else None,
    )
    for account_id, other in ((members[0], members[1]), (members[1], members[0])):
        state = "declined" if result == "declined" and account_id == members[0] else "pending"
        await bed.sql(
            "INSERT INTO connection_participants (id, opportunity_id, account_id,"
            " other_account_id, state, decided_at) VALUES (gen_random_uuid(), :o, :a, :b, :s, :d)",
            o=opp_id,
            a=account_id,
            b=other,
            s=state,
            d=moment if state != "pending" else None,
        )
    votes = []
    for cupid_id in who:
        vote_id = uuid.uuid4()
        votes.append(vote_id)
        await bed.sql(
            "INSERT INTO evaluations (id, operation_id, cupid_account_id, cycle, decision,"
            " policy_version, cycle_policy_version, engine_version, created_at) VALUES"
            " (:i, gen_random_uuid(), :c, 1, 'fit', 'ev', 'cy', 'mm-1', :t)",
            i=vote_id,
            c=cupid_id,
            t=moment,
        )
        await bed.sql(
            "INSERT INTO connection_evidence (opportunity_id, evaluation_id, cupid_account_id,"
            " decision) VALUES (:o, :v, :c, 'fit')",
            o=opp_id,
            v=vote_id,
            c=cupid_id,
        )
    if result == "match":
        await bed.sql(
            "INSERT INTO matches (id, account_low, account_high, opportunity_id, status,"
            " rules_version, created_at) VALUES (:i, :l, :h, :o, 'active', 'test', :t)",
            i=match_id,
            l=members[0],
            h=members[1],
            o=opp_id,
            t=moment,
        )
        if messages:
            await converse(bed, match_id, members, messages, moment)
    return {
        "opp": opp_id,
        "match": match_id if result == "match" else None,
        "low": members[0],
        "high": members[1],
        "votes": votes,
    }


async def converse(
    bed: Bed, match_id: uuid.UUID, members: list[uuid.UUID], sides: str, at: datetime
) -> None:
    senders = ["low"] if sides == "low" else ["low", "high"]
    await bed.sql(
        "INSERT INTO chat_conversations (match_id, account_low, account_high, last_seq,"
        " last_message_at, last_activity_at) VALUES (:m, :l, :h, :n, :t, :t)",
        m=match_id,
        l=members[0],
        h=members[1],
        n=len(senders),
        t=at,
    )
    for seq, side in enumerate(senders, start=1):
        await bed.sql(
            "INSERT INTO chat_messages (id, conversation_id, seq, sender_side, body,"
            " client_message_id) VALUES (gen_random_uuid(), :m, :q, :s, 'secreto',"
            " gen_random_uuid())",
            m=match_id,
            q=seq,
            s=side,
        )


async def recompute(bed: Bed, who: uuid.UUID) -> None:
    async with bed.sm() as s:
        await recompute_cupid(s, rep_ctx(bed), who, bed.now)
        await s.commit()


async def process(bed: Bed) -> dict[str, int]:
    return await run_once(bed.sm, rep_ctx(bed), bed.now)


async def row(bed: Bed, who: uuid.UUID) -> Any:
    rows = await bed.sql("SELECT * FROM cupid_reputation WHERE account_id = :a", a=who)
    return rows[0] if rows else None


async def ledger(bed: Bed, who: uuid.UUID, kind: str | None = None) -> list[Any]:
    where = " AND kind = :k" if kind else ""
    return await bed.sql(
        f"SELECT * FROM reputation_ledger WHERE account_id = :a{where} ORDER BY id",
        a=who,
        **({"k": kind} if kind else {}),
    )


async def badge_ids(bed: Bed, who: uuid.UUID, *, revoked: bool | None = False) -> set[str]:
    where = "" if revoked is None else f" AND (revoked_at IS NOT NULL) = {revoked}"
    rows = await bed.sql(
        f"SELECT badge_id FROM reputation_badges WHERE account_id = :a{where}", a=who
    )
    return {r.badge_id for r in rows}


def easy_policy(bed: Bed, **changes: Any) -> ReputationPolicy:
    """Small thresholds so a handful of results reaches the ranking (version changed)."""
    levels = (
        LevelRule(LevelId.NEW),
        LevelRule(LevelId.APPRENTICE, min_recommendations=1),
        LevelRule(LevelId.NOTABLE, min_recommendations=2, min_connections=1),
        LevelRule(LevelId.EXPERT, min_recommendations=50, min_connections=50),
        LevelRule(LevelId.TRUSTED, min_recommendations=60, min_connections=60),
        LevelRule(LevelId.REFERENCE, min_recommendations=70, min_connections=70),
    )
    values: dict[str, Any] = {
        "version": "rep-test",
        "levels": levels,
        "ranking_min_resolved": 2,
        "ranking_min_entries": 2,
    }
    values.update(changes)
    ctx = rep_ctx(bed)
    ctx.policy = with_overrides(ctx.policy, **values)
    return ctx.policy


def reward_policy(bed: Bed, *, expert: int = 3, trusted: int = 4) -> ReputationPolicy:
    """Levels reachable with a few connections: 1 → Destacado, `expert` → Experto, `trusted` →
    De confianza (version changed)."""
    levels = (
        LevelRule(LevelId.NEW),
        LevelRule(LevelId.APPRENTICE, min_recommendations=1),
        LevelRule(LevelId.NOTABLE, min_recommendations=2, min_connections=1),
        LevelRule(LevelId.EXPERT, min_recommendations=expert, min_connections=expert),
        LevelRule(LevelId.TRUSTED, min_recommendations=trusted, min_connections=trusted),
        LevelRule(LevelId.REFERENCE, min_recommendations=70, min_connections=70),
    )
    version = f"rep-rw-{expert}-{trusted}"
    return easy_policy(bed, levels=levels, version=version)


async def wins(bed: Bed, who: uuid.UUID, count: int) -> None:
    for _ in range(count):
        await outcome(bed, who, "match")
    await recompute(bed, who)


async def grants(bed: Bed, who: uuid.UUID) -> dict[tuple[str, str], Any]:
    rows = await bed.sql("SELECT * FROM reputation_rewards WHERE account_id = :a", a=who)
    return {(r.reward_id, r.occurrence): r for r in rows}
