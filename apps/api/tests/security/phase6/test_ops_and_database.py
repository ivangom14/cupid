"""Phase 6 review: dangerous tools (invalidate, reconcile, clean) and database-level integrity."""

import argparse
import uuid
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import IntegrityError

from cupid_api.devtools.evaluations.clean import clean_evaluations
from cupid_api.devtools.matchmaking.common import GuardError, check_target
from cupid_api.modules.evaluations import cli
from cupid_api.modules.evaluations.application.invalidation import invalidate
from cupid_api.modules.evaluations.application.reconcile import reconcile
from tests.evaluations.helpers import (
    assigned,
    cupid,
    cupids,
    cycle_row,
    ev_ctx,
    one_pair,
    vote,
    vote_new,
    votes,
)
from tests.identity.conftest import make_settings
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _cli(bed: Bed, mp: pytest.MonkeyPatch, **options: Any) -> int:
    mp.setattr(cli, "get_settings", lambda: bed.h.app.state.settings)
    defaults: dict[str, Any] = {
        "json": False, "fix": False, "register": False, "evaluation": None,
        "cupid": None, "reason": None, "actor": None, "confirm": False,
    }  # fmt: skip
    return int(await cli._run(argparse.Namespace(command="invalidate", **{**defaults, **options})))


# ------------------------------------------------------------------ invalidate
async def test_invalidate_changes_nothing_without_confirm_and_validates_its_input(
    bed: Bed, monkeypatch: pytest.MonkeyPatch
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 3)
    for p in people:
        await vote_new(bed, p, "fit")
    before = await cycle_row(bed, pair_id)
    # Dry-run through the real CLI entry point (no --confirm).
    assert await _cli(bed, monkeypatch, cupid=people[0], reason="fraud_confirmed", actor="ops") == 0
    assert {v.status for v in await votes(bed)} == {"valid"}
    assert (await cycle_row(bed, pair_id)).valid_count == before.valid_count == 3
    assert await bed.scalar("SELECT count(*) FROM evaluation_audit") == 0
    # Bad input is refused before touching anything (even with confirm).
    for kwargs in (
        {"cupid_id": people[0], "reason": "because", "actor": "ops"},
        {"cupid_id": people[0], "reason": "fraud_confirmed", "actor": "   "},
        {"cupid_id": people[0], "evaluation_id": uuid.uuid4(), "reason": "technical_error",
         "actor": "ops"},
        {"reason": "technical_error", "actor": "ops"},
    ):  # fmt: skip
        with pytest.raises(ValueError):
            await invalidate(bed.sm, ev_ctx(bed), now=bed.now, confirm=True, **kwargs)
    assert {v.status for v in await votes(bed)} == {"valid"}
    # With confirm only THAT Cupid's valid votes change, and the audit row names the actor.
    await invalidate(
        bed.sm, ev_ctx(bed), cupid_id=people[0], reason="fraud_confirmed", actor="ops",
        now=bed.now, confirm=True,
    )  # fmt: skip
    rows = {v.cupid_account_id: v.status for v in await votes(bed)}
    assert rows == {people[0]: "invalidated", people[1]: "valid", people[2]: "valid"}
    assert (await cycle_row(bed, pair_id)).valid_count == 2
    assert (
        await bed.scalar("SELECT actor FROM evaluation_audit WHERE action = 'invalidate'") == "ops"
    )
    # The invalidated vote stays (no deletion) and keeps its reason; the Cupid cannot undo it.
    [bad] = [v for v in await votes(bed) if v.status == "invalidated"]
    assert bad.invalid_reason == "fraud_confirmed" and bad.invalidated_by == "ops"


def test_the_invalidate_cli_requires_reason_actor_and_one_target() -> None:
    for argv in (
        ["invalidate", "--cupid", str(uuid.uuid4()), "--actor", "x"],
        ["invalidate", "--cupid", str(uuid.uuid4()), "--reason", "fraud_confirmed"],
        ["invalidate", "--actor", "x", "--reason", "fraud_confirmed"],
        ["invalidate", "--cupid", str(uuid.uuid4()), "--evaluation", str(uuid.uuid4()),
         "--reason", "fraud_confirmed", "--actor", "x"],
        ["invalidate", "--cupid", "x", "--reason", "fraud_confirmed", "--actor", "x"],
        ["invalidate", "--cupid", str(uuid.uuid4()), "--reason", "whim", "--actor", "x"],
    ):  # fmt: skip
        with pytest.raises(SystemExit):
            cli.main(argv)


# ------------------------------------------------------------------ reconcile / clean
async def test_reconcile_fix_rebuilds_aggregates_but_never_deletes_or_alters_votes(
    bed: Bed,
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 4)
    for i, p in enumerate(people):
        await vote_new(bed, p, "fit" if i % 2 else "no_fit")
    snapshot = [(v.id, v.cupid_account_id, v.decision, v.status) for v in await votes(bed)]
    await bed.sql("UPDATE evaluation_pair_cycles SET fits = 4, no_fits = 0, valid_count = 4")
    await bed.sql("DELETE FROM evaluation_cupid_daily")
    report = await reconcile(bed.sm, ev_ctx(bed), bed.now, fix=True)
    assert not report.clean
    assert [(v.id, v.cupid_account_id, v.decision, v.status) for v in await votes(bed)] == snapshot
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits) == (2, 2)
    assert (await reconcile(bed.sm, ev_ctx(bed), bed.now, fix=False)).clean


async def test_the_clean_tool_deletes_only_marked_synthetic_votes_and_refuses_production(
    bed: Bed,
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    synthetic, real = await cupid(bed, "Synth"), await cupid(bed, "Real")
    await bed.sql(
        "INSERT INTO dev_synthetic_accounts (account_id, dataset, seed) VALUES (:a, 'sec', 1)",
        a=synthetic,
    )
    await vote_new(bed, synthetic, "no_fit")
    await vote_new(bed, real, "fit")
    settings = bed.h.app.state.settings
    dry = await clean_evaluations(settings, bed.sm, "sec", apply=False)
    assert dry["votes"] == 1 and dry["votesOfOthersKept"] == 1
    assert len(await votes(bed)) == 2  # dry-run: nothing touched
    other = await clean_evaluations(settings, bed.sm, "other-dataset", apply=True)
    assert other["votes"] == 0 and len(await votes(bed)) == 2  # another dataset: nothing matches
    await clean_evaluations(settings, bed.sm, "sec", apply=True)
    rows = await votes(bed)
    assert [v.cupid_account_id for v in rows] == [real]  # the real Cupid's vote survives
    cycle = await cycle_row(bed, pair_id)
    assert (cycle.fits, cycle.no_fits, cycle.valid_count) == (1, 0, 1)
    # Guards: deployed environments and non-development databases are refused.
    for env in ("production", "staging"):
        with pytest.raises(GuardError):
            check_target(make_settings().model_copy(update={"app_env": env}))
    for url in (
        "postgresql+psycopg://u:p@localhost:5432/cupid_prod",
        "postgresql+psycopg://u:p@localhost:5432/appdata",
        "postgresql+psycopg://u:p@db.example.com:5432/cupid_dev",
    ):
        with pytest.raises(GuardError):
            check_target(make_settings().model_copy(update={"database_url": SecretStr(url)}))


# ------------------------------------------------------------------ the database refuses
_INSERT = (
    "INSERT INTO evaluations (id, operation_id, cupid_account_id, pair_id, member_low,"
    " member_high, assignment_id, cycle, decision, status, invalid_reason, detached_at,"
    " policy_version, cycle_policy_version, engine_version) VALUES (gen_random_uuid(), :op,"
    " :c, :p, :l, :h, :a, :y, :d, :st, :ir, :da, 'sup-1', 'cyc-1', 'mm-1')"
)


async def test_direct_sql_cannot_forge_duplicate_orphan_or_self_votes(bed: Bed) -> None:
    woman, man, pair_id = await one_pair(bed)
    c, other = await cupid(bed, "C0"), await cupid(bed, "C1")
    voted = await vote_new(bed, c, "fit")
    spare = await assigned(bed, other)
    low, high = sorted((woman, man))
    good: dict[str, Any] = {
        "op": uuid.uuid4(), "c": other, "p": pair_id, "l": low, "h": high,
        "a": spare.assignment.id, "y": 1, "d": "no_fit", "st": "valid", "ir": None, "da": None,
    }  # fmt: skip
    forged: list[dict[str, Any]] = [
        {"op": voted.operation_id, "c": c, "a": voted.assignment_id},  # same op and assignment
        {"a": voted.assignment_id},  # somebody else's assignment
        {"c": woman},  # self vote of a pair member (also not the assignment's Cupid)
        {"a": None},  # pair without assignment
        {"l": None},  # a pair without its members (would dodge the self-vote check)
        {"c": None},  # anonymous but still valid
        {"d": "maybe"},
        {"d": "FIT"},
        {"y": 2},
        {"st": "invalidated"},  # invalidated without reason
        {"st": "valid", "ir": "fraud_confirmed"},  # valid with reason
        {"st": "deleted"},
    ]
    for change in forged:
        with pytest.raises(IntegrityError):
            await bed.sql(_INSERT, **{**good, **change})
            pytest.fail(f"the database accepted {change}")
    assert len(await votes(bed)) == 1
    await bed.sql(_INSERT, **good)  # the faithful one is accepted: the checks are not over-tight
    assert len(await votes(bed)) == 2
    # A second vote of the same Cupid on the same pair and cycle (new operation, new assignment
    # impossible) is refused by the unique key even through a manually added assignment row.
    with pytest.raises(IntegrityError):
        await bed.sql(_INSERT, **{**good, "op": uuid.uuid4()})


async def test_direct_sql_cannot_corrupt_the_counters(bed: Bed) -> None:
    await one_pair(bed)
    await vote_new(bed, await cupid(bed, "C0"), "fit")
    for statement in (
        "UPDATE evaluation_pair_cycles SET fits = -1",
        "UPDATE evaluation_pair_cycles SET valid_count = 99",
        "UPDATE evaluation_pair_cycles SET confidence = 1001",
        "UPDATE evaluation_cupid_daily SET fits = -1",
        "UPDATE evaluation_pair_cycles SET support_state = 'liked'",
        "UPDATE evaluation_pair_cycles SET status = 'gone'",
        "UPDATE matchmaking_pairs SET evaluation_priority = 9",
        "UPDATE matchmaking_pairs SET evaluation_cycle = 0",
    ):
        with pytest.raises(IntegrityError):
            await bed.sql(statement)


async def test_a_second_vote_for_the_same_pair_and_cycle_is_refused_at_the_api_level_too(
    bed: Bed,
) -> None:
    _w, _m, _p = await one_pair(bed)
    c = await cupid(bed, "C0")
    item = await assigned(bed, c)
    await vote(bed, c, item.assignment.id, "fit")
    again = await vote(bed, c, item.assignment.id, "fit")  # replay, not a second vote
    assert again.replayed and len(await votes(bed)) == 1
