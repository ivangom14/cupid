"""Independent security review of Phase 5 (matchmaking): every test pins a verified property or a
fixed finding (see `docs/phases/contracts/05-report-D3.md`). Real PostgreSQL, fictitious people."""

import asyncio
import logging
import uuid
from datetime import date
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import sqlalchemy as sa
from sqlalchemy import event

from cupid_api.modules.matchmaking.application.assignment import slot_order
from cupid_api.modules.matchmaking.application.generation import GENERATOR_LOCK
from tests.matchmaking.helpers import Bed, json_keys, write_photo_files
from tests.matchmaking.test_hub import real

pytestmark = pytest.mark.db

PASSWORD = {"password": "horse-staple-lantern-42", "confirm": "DELETE"}

ALLOWED_KEYS = {
    "items",
    "exhausted",
    "previewNavigation",
    "maxOpen",
    "id",
    "status",
    "assignedAt",
    "expiresAt",
    "viewedAt",
    "first",
    "second",
    "sparks",
    "mediaExpiresAt",
    "slot",
    "firstName",
    "age",
    "city",
    "occupation",
    "bio",
    "interests",
    "lifestyle",
    "traits",
    "prompts",
    "photos",
    "questionId",
    "answer",
    "position",
    "width",
    "height",
    "crop",
    "urls",
    "full",
    "thumb",
    "x",
    "y",
    "kind",
    "label",
}


async def _population(bed: Bed) -> list[uuid.UUID]:
    people = []
    for i in range(3):
        people.append(await bed.person(f"Ana{i}", photos=2, born=date(1992, 1, 1 + i)))
        people.append(
            await bed.person(
                f"Beto{i}", gender="man", genders=("woman",), photos=2, born=date(1991, 1, 1 + i)
            )
        )
    await bed.generate()
    await write_photo_files(bed)
    return people


# ----------------------------------------------------------------------------- response / logs
async def test_response_keys_are_exactly_the_public_projection_and_logs_stay_clean(
    bed: Bed, caplog: pytest.LogCaptureFixture
) -> None:
    people = await _population(bed)
    cupid = await bed.api_user("cupido@example.com", "Cupido")
    with caplog.at_level(logging.DEBUG):
        r = await cupid.request(2)
        item = r.json()["items"][0]
        for url in (item["first"]["photos"][0]["urls"]["full"],):
            assert (await bed.h.client.get(url)).status_code == 200
        await cupid.post(f"/cupid/assignments/{item['id']}/view")
        await cupid.get("/cupid/assignments")
    assert json_keys(r.json()) <= ALLOWED_KEYS
    text = caplog.text.lower()
    private = [str(p) for p in people] + [str(cupid.id), "1992-01", "1991-01", "ana0", "beto1"]
    photo_ids = [str(x.id) for x in await bed.sql("SELECT id FROM profile_photos")]
    for needle in [*private, *photo_ids]:
        assert needle.lower() not in text, needle


# ----------------------------------------------------------------------------- bodies / abuse
@pytest.mark.parametrize("body", [{"want": 6}, {"want": 0}, {"want": 2, "cupidId": "x"}, {"x": 1}])
async def test_top_up_body_manipulation_is_rejected_and_creates_nothing(
    bed: Bed, body: dict[str, Any]
) -> None:
    await _population(bed)
    cupid = await bed.api_user()
    r = await cupid.post("/cupid/assignments", body)
    assert r.status_code == 422
    assert await bed.assignments(cupid.id) == []


async def test_view_and_skip_ignore_bodies_and_view_counts_once(bed: Bed) -> None:
    await _population(bed)
    cupid = await bed.api_user()
    item = (await cupid.request(1)).json()["items"][0]
    for _ in range(5):
        r = await cupid.post(f"/cupid/assignments/{item['id']}/view", {"viewed": 99, "n": 7})
        assert r.status_code == 200
    assert await bed.scalar("SELECT sum(viewed_count) FROM matchmaking_pairs") == 1
    assert await bed.scalar("SELECT sum(viewed) FROM matchmaking_exposure") == 2


async def test_preview_navigation_is_impossible_in_production(bed: Bed) -> None:
    await _population(bed)
    cupid = await bed.api_user()
    item = (await cupid.request(1)).json()["items"][0]
    bed.ctx.settings = bed.ctx.settings.model_copy(update={"app_env": "production"})
    assert bed.ctx.settings.preview_navigation is False
    r = await cupid.post(f"/cupid/assignments/{item['id']}/preview-skip")
    assert r.status_code == 403 and r.json()["code"] == "preview_navigation_disabled"
    assert (await cupid.get("/cupid/assignments")).json()["previewNavigation"] is False
    assert [a.status for a in await bed.assignments(cupid.id)] == ["assigned"]


async def test_synthetic_accounts_never_enter_the_index_in_production(bed: Bed) -> None:
    ana = await bed.person("Ana", index=False)
    await bed.sql(
        "INSERT INTO dev_synthetic_accounts (account_id, dataset, seed) VALUES (:a, 'x', 1)",
        a=ana,
    )
    bed.ctx.settings = bed.ctx.settings.model_copy(update={"app_env": "production"})
    assert bed.ctx.exclude_synthetic
    await bed.refresh(ana)
    assert await bed.scalar("SELECT count(*) FROM matchmaking_candidates") == 0
    bed.ctx.settings = bed.ctx.settings.model_copy(update={"app_env": "development"})
    await bed.refresh(ana)
    assert await bed.scalar("SELECT count(*) FROM matchmaking_candidates") == 1


# ----------------------------------------------------------------------------- media
async def test_malformed_or_out_of_window_signatures_never_touch_the_database(bed: Bed) -> None:
    """FINDING D3-02: the unauthenticated media route queried the DB before any cheap check."""
    await _population(bed)
    cupid = await bed.api_user()
    item = (await cupid.request(1)).json()["items"][0]
    url = item["first"]["photos"][0]["urls"]["full"]
    query = parse_qs(urlsplit(url).query)
    base = url.split("?")[0]
    seen: list[str] = []
    engine = bed.h.app.state.engine.sync_engine

    def record(*args: Any) -> None:
        seen.append(args[2])

    event.listen(engine, "before_cursor_execute", record)
    try:
        bad = [
            f"{base}?exp={query['exp'][0]}&sig=zz",
            f"{base}?exp={query['exp'][0]}&sig={'g' * 64}",
            f"{base}?exp=1&sig={query['sig'][0]}",
            f"{base}?exp={10**15}&sig={query['sig'][0]}",
        ]
        for u in bad:
            assert (await bed.h.client.get(u)).status_code == 404
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert seen == []
    assert (await bed.h.client.get(url)).status_code == 200


async def test_a_disabled_cupid_keeps_no_working_photo_urls(bed: Bed) -> None:
    """FINDING D3-03: media only checked the pair members' accounts, not the Cupid's."""
    await _population(bed)
    cupid = await bed.api_user()
    item = (await cupid.request(1)).json()["items"][0]
    urls = [item["first"]["photos"][0]["urls"]["full"], item["second"]["photos"][0]["urls"]["full"]]
    assert all([(await bed.h.client.get(u)).status_code == 200 for u in urls])
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=cupid.id)
    assert [(await bed.h.client.get(u)).status_code for u in urls] == [404, 404]


async def test_consent_withdrawal_stops_the_photos_and_erases_sensitive_index_data(
    bed: Bed,
) -> None:
    ana = await real(bed, "ana@example.com", "Ana", "woman", "man")
    ben = await real(bed, "ben@example.com", "Ben", "man", "woman")
    await bed.generate()
    cupid = await bed.api_user("cupido@example.com")
    item = (await cupid.request(1)).json()["items"][0]
    urls = [m["photos"][0]["urls"]["full"] for m in (item["first"], item["second"])]
    assert [(await bed.h.client.get(u)).status_code for u in urls] == [200, 200]
    r = await bed.h.put(
        "/api/v1/account/consents",
        {
            "decisions": [
                {"kind": "sensitive_profile_data", "version": "2026-12-dev", "granted": False}
            ]
        },
        token=ana.token,
    )
    assert r.status_code == 200, r.text
    assert not await ana.indexed()
    assert [(await bed.h.client.get(u)).status_code for u in urls] == [404, 404]
    assert (await cupid.get(f"/cupid/assignments/{item['id']}")).status_code == 410
    assert (await bed.pair_status(ana.id, ben.id)).status == "invalidated"
    assert await bed.scalar("SELECT count(*) FROM matchmaking_candidates") == 1  # only Ben


# ----------------------------------------------------------------------------- deletion
async def test_account_deletion_leaves_no_matchmaking_rows_of_the_person(bed: Bed) -> None:
    """FINDING D3-01: the tombstoned account id stayed linked in pairs (score, bucket) and
    assignments because the account row is never physically deleted (no FK cascade)."""
    ana = await real(bed, "ana@example.com", "Ana", "woman", "man")
    ben = await real(bed, "ben@example.com", "Ben", "man", "woman")
    await bed.generate()
    cupid = await bed.api_user("cupido@example.com")
    assert len((await cupid.request(1)).json()["items"]) == 1
    await bed.sql(
        "INSERT INTO dev_synthetic_accounts (account_id, dataset, seed) VALUES (:a, 'x', 1)",
        a=ana.id,
    )
    for user in (cupid.token, ana.token):
        r = await bed.h.post("/api/v1/account/deletion", PASSWORD, token=user)
        assert r.status_code == 202, r.text
    for who in (cupid.id, ana.id):
        for table, column in (
            ("matchmaking_candidates", "account_id"),
            ("matchmaking_exposure", "account_id"),
            ("matchmaking_assignments", "cupid_account_id"),
            ("dev_synthetic_accounts", "account_id"),
            ("matchmaking_pairs", "account_low"),
            ("matchmaking_pairs", "account_high"),
        ):
            n = await bed.scalar(f"SELECT count(*) FROM {table} WHERE {column} = :a", a=who)
            assert n == 0, (table, column)
    # The partner stays indexed with a recounted, non-negative counter.
    assert (
        await bed.scalar(
            "SELECT active_pair_count FROM matchmaking_candidates WHERE account_id = :a", a=ben.id
        )
        == 0
    )


# ----------------------------------------------------------------------------- concurrency
async def test_on_demand_generation_never_waits_for_another_generator(bed: Bed) -> None:
    for i in range(2):
        await bed.person(f"Ana{i}")
        await bed.person(f"Beto{i}", gender="man", genders=("woman",))
    cupid = await bed.person("Cupido", seeking=False)
    async with bed.sm() as holder:
        got = await holder.scalar(
            sa.text("SELECT pg_try_advisory_xact_lock(:a, :b)"),
            {"a": GENERATOR_LOCK[0], "b": GENERATOR_LOCK[1]},
        )
        assert got
        result = await asyncio.wait_for(bed.assign(cupid, 2), timeout=15)
        assert result.items == [] and result.exhausted
        await holder.rollback()


async def test_concurrent_top_ups_and_invalidations_never_leave_a_bad_open_assignment(
    bed: Bed,
) -> None:
    people = await _population(bed)
    cupids = [await bed.person(f"Cu{i}", seeking=False) for i in range(4)]
    await bed.generate()

    async def churn() -> None:
        for _ in range(3):
            await bed.sql(
                "UPDATE search_preferences SET age_max = 30, version = version + 1"
                " WHERE account_id = :a",
                a=people[0],
            )
            await bed.refresh(people[0])
            await bed.sql(
                "UPDATE search_preferences SET age_max = 45, version = version + 1"
                " WHERE account_id = :a",
                a=people[0],
            )
            await bed.refresh(people[0])

    await asyncio.gather(
        *(bed.assign(c, 3) for c in cupids), *(bed.assign(c, 3) for c in cupids), churn()
    )
    bad = await bed.sql(
        "SELECT a.id FROM matchmaking_assignments a JOIN matchmaking_pairs p ON p.id = a.pair_id"
        " WHERE a.status IN ('assigned', 'viewed') AND (p.status <> 'active'"
        " OR p.revision <> a.pair_revision OR a.cupid_account_id IN (p.account_low, p.account_high))"
    )
    assert bad == []
    per_cupid = await bed.sql(
        "SELECT count(*) FROM matchmaking_assignments WHERE status IN ('assigned', 'viewed')"
        " GROUP BY cupid_account_id"
    )
    assert all(n[0] <= bed.ctx.config.max_open_per_cupid for n in per_cupid)
    assert await bed.scalar("SELECT max(assigned_count) FROM matchmaking_pairs") <= (
        bed.ctx.config.max_assignments_per_pair
    )


async def test_a_cupid_who_starts_seeking_after_being_assigned_never_judges_themselves(
    bed: Bed,
) -> None:
    await _population(bed)
    me = await bed.person("Yo", seeking=False)
    first = await bed.assign(me, 3)
    assert first.items
    await bed.sql("UPDATE profiles SET is_seeking = true WHERE account_id = :a", a=me)
    await bed.refresh(me)
    await bed.generate()
    again = await bed.assign(me, 3)
    for item in [*first.items, *again.items]:
        assert me not in (item.pair.account_low, item.pair.account_high)
    assert (
        await bed.sql(
            "SELECT 1 FROM matchmaking_assignments a JOIN matchmaking_pairs p ON p.id = a.pair_id"
            " WHERE a.cupid_account_id = :c AND :c IN (p.account_low, p.account_high)",
            c=me,
        )
        == []
    )


async def test_media_slot_order_never_maps_a_slot_to_a_stranger(bed: Bed) -> None:
    await _population(bed)
    cupid = await bed.api_user()
    item = (await cupid.request(1)).json()["items"][0]
    row = (
        await bed.sql(
            "SELECT p.account_low, p.account_high FROM matchmaking_assignments a"
            " JOIN matchmaking_pairs p ON p.id = a.pair_id WHERE a.id = :a",
            a=item["id"],
        )
    )[0]
    first, second = slot_order(uuid.UUID(item["id"]), row.account_low, row.account_high)
    assert {first, second} == {row.account_low, row.account_high}
