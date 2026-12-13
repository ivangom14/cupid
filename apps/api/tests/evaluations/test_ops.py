"""Operations CLI and the read interface for Phase 7."""

import argparse
import json
import uuid
from typing import Any

import pytest

from cupid_api.modules.evaluations import cli
from cupid_api.modules.evaluations.application.support_queries import (
    contributing_evaluations,
    supported_pairs,
)
from tests.evaluations.helpers import cupids, cycle_row, one_pair, vote_new, votes
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db


async def _cli(
    bed: Bed,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    **options: Any,
) -> tuple[int, str]:
    monkeypatch.setattr(cli, "get_settings", lambda: bed.h.app.state.settings)
    capsys.readouterr()
    defaults: dict[str, Any] = {
        "json": False,
        "fix": False,
        "register": False,
        "evaluation": None,
        "cupid": None,
        "reason": None,
        "actor": None,
        "confirm": False,
    }
    code = await cli._run(argparse.Namespace(command=command, **{**defaults, **options}))
    return code, capsys.readouterr().out


async def test_stats_reports_numbers_and_no_identifiers(
    bed: Bed, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    woman, man, pair_id = await one_pair(bed)
    people = await cupids(bed, 3)
    for person in people:
        await vote_new(bed, person, "fit")
    code, out = await _cli(bed, monkeypatch, capsys, "stats", json=True)
    assert code == 0
    stats = json.loads(out)
    assert stats["votes"]["total"] == 3 and stats["votes"]["byStatus"]["valid"] == 3
    for secret in (woman, man, pair_id, *people):
        assert str(secret) not in out
    code, plain = await _cli(bed, monkeypatch, capsys, "stats")
    assert code == 0 and "votes" in plain


async def test_reconcile_reports_then_fixes_a_tampered_aggregate(
    bed: Bed, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    for person in await cupids(bed, 3):
        await vote_new(bed, person, "fit")
    code, out = await _cli(bed, monkeypatch, capsys, "reconcile")
    assert code == 0, out
    await bed.sql(
        "UPDATE evaluation_pair_cycles SET fits = 0, no_fits = 3, valid_count = 3 WHERE pair_id = :p",
        p=pair_id,
    )
    code, out = await _cli(bed, monkeypatch, capsys, "reconcile")
    assert code == 1 and "--fix" in out  # report only, nothing changed
    assert (await cycle_row(bed, pair_id)).fits == 0
    code, out = await _cli(bed, monkeypatch, capsys, "reconcile", fix=True)
    assert (await cycle_row(bed, pair_id)).fits == 3
    code, _ = await _cli(bed, monkeypatch, capsys, "reconcile")
    assert code == 0


async def test_invalidate_is_a_dry_run_until_confirmed_and_is_audited(
    bed: Bed, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _w, _m, pair_id = await one_pair(bed)
    people = await cupids(bed, 4)
    for person in people:
        await vote_new(bed, person, "fit")
    assert (await cycle_row(bed, pair_id)).fits == 4
    options = {"cupid": people[0], "reason": "fraud_confirmed", "actor": "ops"}
    code, out = await _cli(bed, monkeypatch, capsys, "invalidate", **options)
    assert code == 0 and "dry-run" in out
    assert len(await votes(bed, status="valid")) == 4
    assert await bed.scalar("SELECT count(*) FROM evaluation_audit") == 0
    code, out = await _cli(bed, monkeypatch, capsys, "invalidate", confirm=True, **options)
    assert code == 0 and "dry-run" not in out
    assert len(await votes(bed, status="valid")) == 3
    assert (await cycle_row(bed, pair_id)).fits == 3
    bad = await votes(bed, status="invalidated")
    assert bad[0].invalid_reason == "fraud_confirmed" and bad[0].invalidated_by == "ops"
    assert await bed.scalar("SELECT count(*) FROM evaluation_audit") >= 1
    with pytest.raises(ValueError, match="reason"):
        await _cli(
            bed, monkeypatch, capsys, "invalidate", confirm=True, **{**options, "reason": "because"}
        )


async def test_policy_and_cycles_commands(
    bed: Bed, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = await _cli(bed, monkeypatch, capsys, "policy", register=True)
    assert code == 0 and "sup-1" in out and "registered" in out
    assert await bed.scalar("SELECT count(*) FROM evaluation_policies") == 3
    code, out = await _cli(bed, monkeypatch, capsys, "cycles")
    assert code == 0 and out.startswith("cycles:")


async def test_supported_pairs_and_contributing_evaluations(bed: Bed) -> None:
    woman, man, pair_id = await one_pair(bed)
    async with bed.sm() as s:
        assert (await supported_pairs(s)).items == []
    people = await cupids(bed, 5)
    for person in people:
        await vote_new(bed, person, "fit")
    async with bed.sm() as s:
        page = await supported_pairs(s)
        assert len(page.items) == 1 and page.next_cursor is None
        item = page.items[0]
        assert item.pair_id == pair_id and item.support_state == "supported"
        assert {item.account_low, item.account_high} == {woman, man}
        assert item.pair_status == "active" and item.fits == 5
        used = await contributing_evaluations(s, pair_id, 1)
        assert len(used) == 5 and {u.cupid_account_id for u in used} == set(people)
        with pytest.raises(ValueError):
            await supported_pairs(s, cursor="garbage")
        assert await contributing_evaluations(s, uuid.uuid4(), 1) == []
    # An invalidated pair is reported as such: the support is history, not an authorisation.
    await bed.sql("UPDATE matchmaking_pairs SET status = 'invalidated', invalid_reason = 'x'")
    async with bed.sm() as s:
        shown = (await supported_pairs(s)).items
        assert shown == [] or shown[0].pair_status == "invalidated"
