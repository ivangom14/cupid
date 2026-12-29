"""The ten complete demo users (`devtools.showcase`): plan checks (pure) and a full run on the real
PostgreSQL `cupid_test` through the product services."""

import math
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.devtools import showcase
from cupid_api.modules.identity.infrastructure.hasher import Argon2PasswordHasher
from cupid_api.modules.profiles.domain.catalog import INTERESTS, PROFILE_LIMITS
from cupid_api.modules.reputation.domain.policy import ReputationPolicy
from cupid_api.modules.reputation.domain.scoring import (
    AbuseContext,
    ContributionFact,
    compute_stats,
)
from cupid_api.modules.reputation.domain.vocabulary import Feedback
from tests.identity.conftest import make_settings

EMAILS = {
    "nuriafull@example.com", "juanfull@example.com", "laurafull@example.com",
    "carlosfull@example.com", "marta.full@example.com", "pablofull@example.com",
    "elenafull@example.com", "davidfull@example.com", "sofiafull@example.com",
    "alvarofull@example.com",
}  # fmt: skip
RANKED = {"nuria", "elena", "carlos", "pablo", "alvaro"}


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
async def sm(settings: Settings) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_engine(settings)
    yield create_sessionmaker(engine)
    await engine.dispose()


async def scalar(sm: async_sessionmaker[AsyncSession], sql: str, **params: object) -> int:
    async with sm() as session:
        value = await session.scalar(sa.text(sql), params)
        await session.rollback()
    return int(value or 0)


def _accepts(who: showcase.Demo, other: showcase.Demo) -> bool:
    gender_ok = who.any_gender or other.gender in who.genders
    return gender_ok and who.age_min <= other.age <= who.age_max


# ----------------------------------------------------------------------------------- pure
def test_ten_adult_complete_profiles_within_the_product_limits() -> None:
    assert {p.email for p in showcase.PEOPLE} == EMAILS
    ids = {i.value for i in INTERESTS}
    for p in showcase.PEOPLE:
        assert 30 <= p.age <= 45
        assert len(p.bio + showcase.LABEL) <= PROFILE_LIMITS.bio_max
        assert 0 < len(p.occupation) <= PROFILE_LIMITS.occupation_max
        assert 3 <= len(p.interests) <= PROFILE_LIMITS.interests_max
        assert set(p.interests) <= ids and len(set(p.interests)) == len(p.interests)
        assert p.any_gender != bool(p.genders)  # explicit: `anyGender` or a list, never empty


def test_every_planned_pair_is_reciprocal_and_has_five_distinct_outside_voters() -> None:
    planned = {
        **{p: v[0] for p, v in showcase.DECLINED.items()},
        **showcase.MATCHES,
        **{p: v[0] for p, v in showcase.OPEN.items()},
    }
    for pair in [*planned, *showcase.IN_PROGRESS]:
        a, b = showcase.BY_KEY[pair[0]], showcase.BY_KEY[pair[1]]
        assert _accepts(a, b) and _accepts(b, a), pair
    for pair, spec in planned.items():
        voters = spec.split()
        assert len(set(voters)) == 5 and not set(voters) & set(pair), pair
    used = [*planned, *showcase.IN_PROGRESS]
    assert len({frozenset(p) for p in used}) == len(used)  # each pair in one role only


def test_the_plan_gives_a_real_ranking_without_anti_abuse_anomalies() -> None:
    """The same domain function the pipeline runs: five Cupids reach «Destacado» with ten
    counted results, nobody trips an anti-abuse rule, and nothing is assigned by hand."""
    policy = ReputationPolicy()
    ids = {p.key: uuid.uuid5(uuid.NAMESPACE_URL, p.key) for p in showcase.PEOPLE}
    now = datetime.now(UTC)
    replies = {pair for pair, msgs in showcase.CHATS.items() if len({m[0] for m in msgs}) == 2}
    positives: dict[tuple[str, str], int] = {}
    for pair, _who in showcase.FEEDBACK:
        positives[pair] = positives.get(pair, 0) + 1
    roles = {
        **{p: ("closed", v[0]) for p, v in showcase.DECLINED.items()},
        **{p: ("matched", v) for p, v in showcase.MATCHES.items()},
        **{p: ("open", v[0]) for p, v in showcase.OPEN.items()},
    }
    bands: dict[str, int] = {}
    for cupid in ids:
        facts, contacts, crediting = [], set(), set()
        for pair, (status, spec) in roles.items():
            if status == "matched" and cupid in pair:
                contacts |= set(pair) - {cupid}
                crediting |= set(spec.split())
            if cupid not in spec.split():
                continue
            low, high = sorted((ids[pair[0]], ids[pair[1]]))
            fb = positives.get(pair, 0)
            facts.append(
                ContributionFact(
                    uuid.uuid4(), low, high, status,
                    "declined" if status == "closed" else None, False,
                    None if status == "open" else now,
                    uuid.uuid4() if status == "matched" else None,
                    reciprocal=pair in replies,
                    feedback_low=Feedback.POSITIVE if fb >= 1 else None,
                    feedback_high=Feedback.POSITIVE if fb >= 2 else None,
                )
            )  # fmt: skip
        stats = compute_stats(
            facts,
            AbuseContext(frozenset(ids[c] for c in contacts), frozenset(ids[c] for c in crediting)),
            policy,
        )
        assert stats.anomalies == (), cupid
        if cupid in RANKED:
            assert stats.resolved >= policy.ranking_min_resolved
            assert stats.score >= policy.rule(policy.ranking_min_level).min_score
            bands[cupid] = math.floor(stats.score / policy.ranking_band_width + 1e-9)
    assert len(bands) >= policy.ranking_min_entries
    assert len(set(bands.values())) >= 2  # shared and distinct positions


# ------------------------------------------------------------------------------ database
async def test_setup_builds_the_ecosystem_through_the_services_and_is_idempotent(
    settings: Settings, sm: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    media = tmp_path / "media"
    report = await showcase.setup(settings, media)
    assert report.notes == []
    assert (report.created, report.votes, report.matches, report.messages) == (10, 87, 4, 22)
    marked = "SELECT account_id FROM dev_synthetic_accounts WHERE dataset = 'completa'"
    assert await scalar(sm, f"SELECT count(*) FROM ({marked}) m") == 10

    # Login works with the documented development password (Argon2id, never plain text).
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)
    async with sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT a.email, c.password_hash FROM accounts a JOIN password_credentials c "
                    f"ON c.account_id = a.id WHERE a.id IN ({marked})"
                )
            )
        ).all()
        await session.rollback()
    assert {r[0] for r in rows} == EMAILS
    for _email, digest in rows:
        assert digest.startswith("$argon2id$") and showcase.DEMO_PASSWORD not in digest
        assert await hasher.verify(digest, showcase.DEMO_PASSWORD)

    # Complete, visible candidates with ready photos.
    assert await scalar(sm, f"SELECT count(*) FROM matchmaking_candidates WHERE account_id IN ({marked})") == 10  # fmt: skip
    assert await scalar(sm, f"SELECT count(DISTINCT account_id) FROM profile_photos WHERE status = 'ready' AND account_id IN ({marked})") == 10  # fmt: skip

    # Recommendations: 8 declined (closed by the real expiry), 4 matched, 4 open.
    by_state = "SELECT count(*) FROM connection_opportunities WHERE status = :s AND coalesce(close_reason, '') = :r"  # fmt: skip
    assert await scalar(sm, by_state, s="closed", r="declined") == 8
    assert await scalar(sm, by_state, s="matched", r="") == 4
    assert await scalar(sm, by_state, s="open", r="") == 4
    assert await scalar(sm, "SELECT count(*) FROM matches WHERE status = 'active'") == 4
    # One conversation without an answer, the others with both sides writing.
    answered = (
        "SELECT count(*) FROM (SELECT conversation_id FROM chat_messages GROUP BY conversation_id "
        "HAVING count(DISTINCT sender_side) = 2) t"
    )
    assert await scalar(sm, answered) == 3
    assert await scalar(sm, "SELECT count(*) FROM chat_messages") == 22

    # Evaluations still in progress, and nothing for an operator to review.
    open_pairs = (
        "SELECT count(*) FROM matchmaking_pairs WHERE status = 'active' AND evaluation_open "
        "AND recommendation_lock IS NULL"
    )
    assert await scalar(sm, open_pairs) >= len(showcase.IN_PROGRESS)
    assert await scalar(sm, "SELECT count(*) FROM reputation_anomalies") == 0
    assert await scalar(sm, "SELECT count(*) FROM evaluation_signals") == 0

    # Reputation and ranking were computed by the pipeline: five ranked, two shared positions.
    ranked = (
        "SELECT count(*) FROM reputation_ranking_entries WHERE run_id = "
        "(SELECT max(id) FROM reputation_ranking_runs)"
    )
    assert await scalar(sm, ranked) == 5
    positions = (
        "SELECT count(DISTINCT position) FROM reputation_ranking_entries WHERE run_id = "
        "(SELECT max(id) FROM reputation_ranking_runs)"
    )
    assert await scalar(sm, positions) == 2
    levels = "SELECT count(DISTINCT level) FROM cupid_reputation"
    assert await scalar(sm, levels) == 3
    assert await scalar(sm, "SELECT count(*) FROM reputation_badges WHERE revoked_at IS NULL") > 0

    # Running it again changes nothing.
    again = await showcase.setup(settings, media)
    assert (again.created, again.votes, again.decisions, again.messages, again.opportunities) == (
        0, 0, 0, 0, 0,
    )  # fmt: skip
    assert await scalar(sm, "SELECT count(*) FROM evaluations") == 87
    assert await scalar(sm, "SELECT count(*) FROM chat_messages") == 22

    # And `clean` removes exactly the dataset.
    await showcase.remove(settings, media, apply=True)
    assert await scalar(sm, f"SELECT count(*) FROM ({marked}) m") == 0
    assert (
        await scalar(sm, "SELECT count(*) FROM accounts WHERE email LIKE '%full@example.com'") == 0
    )
