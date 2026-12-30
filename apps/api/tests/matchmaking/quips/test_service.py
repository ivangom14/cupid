"""Generation, reuse, concurrency, failures and limits of `get_or_generate` (real PostgreSQL)."""

import asyncio
import logging
import uuid
from datetime import timedelta
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from cupid_api.core.llm import DisabledGenerator, FakeGenerator, LlmError, LlmErrorCode
from cupid_api.modules.matchmaking.application.quips import (
    QuipSource,
    get_or_generate,
    quip_stats,
)
from cupid_api.modules.matchmaking.domain.quips import SYSTEM_PROMPT
from cupid_api.modules.matchmaking.infrastructure.models import PairModel
from cupid_api.modules.profiles.application.matchmaking_facts import public_views_many
from tests.matchmaking.helpers import GETAFE, Bed
from tests.matchmaking.quips.helpers import (
    BIO_A,
    BIO_B,
    OTHER_TEXT,
    TEXT,
    Pair,
    ask,
    make_people,
    quip_rows,
    use,
)

pytestmark = pytest.mark.db


def _settings(bed: Bed, **changes: Any) -> None:
    bed.ctx.settings = bed.ctx.settings.model_copy(update=changes)


async def test_generates_once_persists_and_reuses(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed)
    first = await ask(bed, pair)
    assert (first.text, first.source, first.retry_after_seconds) == (TEXT, "generated", None)
    for _ in range(5):
        assert await ask(bed, pair) == first
    assert fake.calls == 1
    (row,) = await quip_rows(bed)
    assert row.pair_id == pair.id and row.status == "ready" and row.text == TEXT
    assert len(row.context_fingerprint) == 64 and row.policy_version == "quip-3"
    assert (row.generations, row.attempts, row.day_calls) == (1, 1, 1)
    assert row.claim_token is None and row.lease_until is None and row.generated_at == bed.now
    assert BIO_A not in str(row) and BIO_B not in str(row)  # the context is never stored


async def test_concurrent_requests_call_the_provider_once(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed, delay=0.3)
    results = await asyncio.gather(*(ask(bed, pair) for _ in range(8)))
    assert fake.calls == 1
    assert len(await quip_rows(bed)) == 1
    winners = [r for r in results if r.source is QuipSource.GENERATED]
    assert winners and {r.text for r in winners} == {TEXT}
    for loser in (r for r in results if r.source is QuipSource.FALLBACK):
        assert loser.retry_after_seconds == 3
    assert (await ask(bed, pair)).text == TEXT


async def test_pair_is_canonical(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed)
    swapped = Pair(pair.b, pair.a, pair.id)
    assert (await ask(bed, pair)).text == (await ask(bed, swapped)).text
    assert fake.calls == 1


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE profiles SET bio = 'Ahora pinto acuarelas.' WHERE account_id = :a",
        "UPDATE profiles SET occupation = 'Panadería' WHERE account_id = :a",
        "UPDATE profile_interests SET interest_id = 'reading' WHERE account_id = :a"
        " AND interest_id = 'travel'",
    ],
)
async def test_relevant_profile_change_regenerates(bed: Bed, statement: str) -> None:
    pair = await make_people(bed)
    fake = use(bed, TEXT, OTHER_TEXT)
    assert (await ask(bed, pair)).text == TEXT
    await bed.sql(statement, a=pair.a)
    assert (await ask(bed, pair)).text == OTHER_TEXT
    assert fake.calls == 2
    (row,) = await quip_rows(bed)
    assert (row.generations, row.attempts, row.day_calls) == (2, 1, 2)


async def test_irrelevant_change_does_not_regenerate(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed, TEXT, OTHER_TEXT)
    await ask(bed, pair)
    await bed.sql(
        "UPDATE profiles SET locality_id = :c WHERE account_id = :a",
        a=pair.a,
        c=GETAFE,
    )
    await bed.sql("UPDATE search_preferences SET age_max = 60 WHERE account_id = :a", a=pair.a)
    await bed.sql("DELETE FROM profile_photos WHERE account_id = :a", a=pair.a)
    assert (await ask(bed, pair)).text == TEXT
    assert fake.calls == 1


async def test_a_name_change_regenerates(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed, TEXT, OTHER_TEXT)
    await ask(bed, pair)
    await bed.sql("UPDATE profiles SET first_name = 'Nuevo' WHERE account_id = :a", a=pair.a)
    assert (await ask(bed, pair)).text == OTHER_TEXT
    assert fake.calls == 2 and "Nombre: Nuevo" in fake.requests[-1].prompt


async def test_request_carries_only_name_bio_occupation_and_interests(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed)
    await ask(bed, pair)
    (request,) = fake.requests
    assert request.system == SYSTEM_PROMPT
    for expected in (
        "Nombre: Zuleyka",
        "Nombre: Baltasar",
        BIO_A,
        BIO_B,
        "Docente",
        "Naturaleza",
        "Viajar",
        "Música",
    ):
        assert expected in request.prompt
    forbidden = (
        "example.com",
        "1992",
        "1991",
        "34",
        "35",
        "Madrid",
        "woman",
        "Mujer",
        "Hombre",
        str(pair.a),
        str(pair.b),
        str(pair.id),
    )
    for secret in forbidden:
        assert secret not in request.prompt, secret
    words = request.prompt.lower().split()
    assert "man" not in words and "gender" not in words


@pytest.mark.parametrize(
    "outcome, code",
    [
        (LlmErrorCode.TIMEOUT, "timeout"),
        (LlmErrorCode.MISSING_KEY, "missing_key"),
        (LlmErrorCode.AUTH, "auth"),
        (LlmErrorCode.RATE_LIMITED, "rate_limited"),
        (LlmError(LlmErrorCode.UNAVAILABLE), "unavailable"),
        (LlmErrorCode.EMPTY, "empty"),
        (RuntimeError("boom"), "unavailable"),
        ("Corta, de verdad.", "invalid_output"),
        (" ".join(["larga"] * 60), "invalid_output"),
        ("Esta pareja va directa a una noche de sexo y muchas risas tras la cena.", "unsafe"),
    ],
)
async def test_failures_give_a_fallback_and_record_only_a_code(
    bed: Bed, outcome: Any, code: str
) -> None:
    pair = await make_people(bed)
    use(bed, outcome)
    result = await ask(bed, pair)
    assert result.source is QuipSource.FALLBACK and result.text
    assert result.retry_after_seconds == 30
    (row,) = await quip_rows(bed)
    assert (row.status, row.last_error, row.text) == ("failed", code, None)
    assert row.next_attempt_at == bed.now + timedelta(seconds=30)


async def test_slow_provider_is_cut_off(bed: Bed) -> None:
    pair = await make_people(bed)
    use(bed, delay=5)
    _settings(bed, llm_timeout_seconds=0.05)
    result = await ask(bed, pair)
    assert result.source is QuipSource.FALLBACK
    assert (await quip_rows(bed))[0].last_error == "timeout"


async def test_backoff_then_a_bounded_number_of_retries(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed, *[LlmErrorCode.UNAVAILABLE] * 10)
    assert (await ask(bed, pair)).retry_after_seconds == 30
    bed.h.clock.advance(seconds=10)
    early = await ask(bed, pair)
    assert early.retry_after_seconds == 20 and fake.calls == 1
    bed.h.clock.advance(seconds=21)
    assert (await ask(bed, pair)).retry_after_seconds == 300 and fake.calls == 2
    bed.h.clock.advance(seconds=301)
    assert (await ask(bed, pair)).retry_after_seconds is None and fake.calls == 3
    bed.h.clock.advance(days=2)
    assert (await ask(bed, pair)).retry_after_seconds is None and fake.calls == 3
    # A new context is a new chance.
    await bed.sql("UPDATE profiles SET bio = 'Otra bio.' WHERE account_id = :a", a=pair.a)
    fake.script = []
    assert (await ask(bed, pair)).text == TEXT and fake.calls == 4


async def test_retry_succeeds_after_backoff(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed, LlmErrorCode.RATE_LIMITED, TEXT)
    await ask(bed, pair)
    bed.h.clock.advance(seconds=31)
    assert (await ask(bed, pair)).source is QuipSource.GENERATED
    (row,) = await quip_rows(bed)
    assert (row.status, row.attempts, row.last_error, fake.calls) == ("ready", 2, None, 2)


async def test_a_refusal_is_not_retried(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed, LlmErrorCode.REFUSED)
    assert (await ask(bed, pair)).retry_after_seconds is None
    bed.h.clock.advance(days=1)
    assert (await ask(bed, pair)).source is QuipSource.FALLBACK and fake.calls == 1


async def test_generations_per_pair_are_capped(bed: Bed) -> None:
    pair = await make_people(bed)
    fake = use(bed)
    for n in range(8):
        await bed.sql(
            "UPDATE profiles SET bio = :b WHERE account_id = :a", a=pair.a, b=f"Versión {n}."
        )
        result = await ask(bed, pair)
    assert fake.calls == 5
    assert result.source is QuipSource.FALLBACK and result.retry_after_seconds is None


async def test_daily_cap_stops_provider_calls(bed: Bed) -> None:
    one, two = await make_people(bed, "1"), await make_people(bed, "2")
    fake = use(bed)
    _settings(bed, llm_daily_generation_cap=1)
    assert (await ask(bed, one)).source is QuipSource.GENERATED
    blocked = await ask(bed, two)
    assert blocked.source is QuipSource.FALLBACK and blocked.retry_after_seconds is None
    assert fake.calls == 1 and len(await quip_rows(bed)) == 1
    assert (await ask(bed, one)).text == TEXT  # stored ones are still served
    bed.h.clock.advance(days=1)
    assert (await ask(bed, two)).source is QuipSource.GENERATED


async def test_disabled_provider_uses_the_fallback_without_rows(bed: Bed) -> None:
    pair = await make_people(bed)
    assert isinstance(bed.ctx.generator, DisabledGenerator)  # the default
    first = await ask(bed, pair)
    assert first.source is QuipSource.FALLBACK and first.retry_after_seconds is None
    assert await ask(bed, pair) == first
    assert await quip_rows(bed) == []


async def test_abandoned_claim_is_taken_over_and_a_live_one_is_respected(bed: Bed) -> None:
    pair = await make_people(bed)
    use(bed, delay=0)
    await ask(bed, pair)
    await bed.sql(
        "UPDATE matchmaking_pair_quips SET status = 'generating', text = NULL,"
        " claim_token = gen_random_uuid(), lease_until = :t",
        t=bed.now + timedelta(seconds=10),
    )
    fake = use(bed)
    busy = await ask(bed, pair)
    assert busy.source is QuipSource.FALLBACK and busy.retry_after_seconds == 3 and fake.calls == 0
    bed.h.clock.advance(seconds=11)
    assert (await ask(bed, pair)).source is QuipSource.GENERATED and fake.calls == 1


async def test_a_lost_claim_never_overwrites(bed: Bed) -> None:
    pair = await make_people(bed)

    class Stolen(FakeGenerator):
        async def generate(self, system: str, prompt: str) -> str:
            await bed.sql("UPDATE matchmaking_pair_quips SET claim_token = :t", t=uuid.uuid4())
            return await super().generate(system, prompt)

    bed.ctx.generator = Stolen(default=TEXT)
    result = await ask(bed, pair)
    assert result.source is QuipSource.FALLBACK
    (row,) = await quip_rows(bed)
    assert row.status == "generating" and row.text is None


async def test_persistence_errors_still_return_a_fallback(bed: Bed) -> None:
    pair = await make_people(bed)
    use(bed)
    async with bed.sm() as s:
        model = await s.get(PairModel, pair.id)
        assert model is not None
        profiles = await public_views_many(s, {pair.a, pair.b}, bed.now.date())

    def broken() -> Any:
        raise OperationalError("SELECT 1", {}, Exception("down"))

    result = await get_or_generate(broken, bed.ctx, model, profiles, bed.now)  # type: ignore[arg-type]
    assert result.source is QuipSource.FALLBACK


async def test_logs_never_contain_profile_text_quip_or_prompt(
    bed: Bed, caplog: pytest.LogCaptureFixture
) -> None:
    pair = await make_people(bed)
    _settings(bed, llm_api_key=SecretStr("sk-test-not-a-real-key"))
    use(bed, TEXT, LlmErrorCode.AUTH)
    with caplog.at_level(logging.DEBUG):
        await ask(bed, pair)
        await bed.sql(
            "UPDATE profiles SET occupation = 'Jardinería' WHERE account_id = :a", a=pair.a
        )
        await ask(bed, pair)
    ours = [r for r in caplog.records if r.name.startswith("cupid_api")]
    assert {getattr(r, "quip_event", None) for r in ours} >= {"generated", "failed"}
    everything = " ".join(str(r.__dict__) for r in ours) + " ".join(
        r.getMessage() for r in caplog.records if not r.name.startswith("sqlalchemy")
    )
    for secret in (BIO_A, BIO_B, TEXT, "Jardinería", "Zuleyka", "sk-test", SYSTEM_PROMPT[:40]):
        assert secret not in everything


async def test_quip_dies_with_the_pair(bed: Bed) -> None:
    pair = await make_people(bed)
    use(bed)
    await ask(bed, pair)
    await bed.sql("DELETE FROM accounts WHERE id = :a", a=pair.a)
    assert await quip_rows(bed) == []


async def test_stats_are_aggregates_only(bed: Bed) -> None:
    one, two = await make_people(bed, "1"), await make_people(bed, "2")
    use(bed, TEXT, LlmErrorCode.TIMEOUT)
    await ask(bed, one)
    await ask(bed, two)
    async with bed.sm() as s:
        stats = await quip_stats(s)
    assert stats["byStatus"] == {"ready": 1, "failed": 1}
    assert stats["byError"] == {"timeout": 1}
    assert stats["byRejectedRule"] == {}
    assert TEXT not in str(stats)


REJECTED = "Visitad https://example.com para conocer a esta pareja de montañeros y arroceros."


async def test_rejected_output_is_kept_for_analysis_but_never_logged(
    bed: Bed, caplog: pytest.LogCaptureFixture
) -> None:
    pair = await make_people(bed)
    use(bed, REJECTED)
    with caplog.at_level(logging.DEBUG):
        result = await ask(bed, pair)
    assert result.source is QuipSource.FALLBACK
    (row,) = await quip_rows(bed)
    assert (row.status, row.last_error, row.text) == ("failed", "invalid_output", None)
    assert (row.rejected_output, row.rejected_rule, row.rejected_at) == (REJECTED, "link", bed.now)
    assert any(getattr(r, "rule", None) == "link" for r in caplog.records)
    assert REJECTED not in " ".join(str(r.__dict__) for r in caplog.records)
    async with bed.sm() as s:
        assert (await quip_stats(s))["byRejectedRule"] == {"link": 1}

    # The same context keeps the record through a successful retry; a new context clears it.
    bed.h.clock.advance(seconds=31)
    use(bed, TEXT)
    assert (await ask(bed, pair)).text == TEXT
    (row,) = await quip_rows(bed)
    assert row.rejected_output == REJECTED
    await bed.sql("UPDATE profiles SET bio = 'Otra bio.' WHERE account_id = :a", a=pair.a)
    use(bed, TEXT)
    await ask(bed, pair)
    (row,) = await quip_rows(bed)
    assert (row.rejected_output, row.rejected_rule, row.rejected_at) == (None, None, None)


async def test_rejected_output_is_truncated_and_can_be_switched_off(bed: Bed) -> None:
    one, two = await make_people(bed, "1"), await make_people(bed, "2")
    use(bed, "palabra " * 400)
    await ask(bed, one)
    (row,) = await quip_rows(bed)
    assert row.rejected_rule == "length" and len(row.rejected_output) == 1000

    _settings(bed, quip_store_rejected=False)
    use(bed, REJECTED)
    await ask(bed, two)
    rows = {r.pair_id: r for r in await quip_rows(bed)}
    assert rows[two.id].last_error == "invalid_output"
    assert rows[two.id].rejected_output is None and rows[two.id].rejected_rule is None


async def test_backfill_generates_for_open_assignments_only(bed: Bed) -> None:
    from cupid_api.modules.matchmaking.application.quip_backfill import backfill_quips
    from tests.matchmaking.quips.helpers import cupid_with_item

    await make_people(bed)
    bed.ctx.generator = DisabledGenerator()
    await cupid_with_item(bed)
    disabled = await backfill_quips(bed.sm, bed.ctx)
    assert disabled.disabled and disabled.pairs == 0 and await quip_rows(bed) == []

    fake = use(bed)
    report = await backfill_quips(bed.sm, bed.ctx)
    assert (report.pairs, report.generated, report.fallback, report.skipped) == (1, 1, 0, 0)
    assert fake.calls == 1
    (row,) = await quip_rows(bed)
    assert row.status == "ready" and row.text == TEXT

    again = await backfill_quips(bed.sm, bed.ctx)  # stored: no second call
    assert (again.generated, fake.calls) == (1, 1)

    await bed.sql("UPDATE matchmaking_assignments SET status = 'expired'")
    closed = await backfill_quips(bed.sm, bed.ctx)
    assert closed.pairs == 0 and fake.calls == 1
