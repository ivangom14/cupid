"""Fast checks of the in-memory recommendation-cycle simulator (no database)."""

from dataclasses import replace
from pathlib import Path

from cupid_api.devtools.connections.simulate import (
    BASE,
    Scenario,
    main,
    metrics_of,
    scenarios,
    simulate_once,
    with_rec,
)
from cupid_api.modules.evaluations.domain.model import SupportState

SMALL = replace(BASE, name="small", people=60, cupids=20, days=42)


def test_the_simulation_is_deterministic_per_seed() -> None:
    a = metrics_of(simulate_once(SMALL, 7))
    assert a == metrics_of(simulate_once(SMALL, 7))
    assert a != metrics_of(simulate_once(SMALL, 8))


def test_the_funnel_is_consistent_and_keeps_its_denominators_apart() -> None:
    run = simulate_once(SMALL, 3)
    m = metrics_of(run)
    assert m["pairs_supported"] > 0
    # Pairs: opportunities can only come from supported pairs; matches from opportunities.
    assert m["pairs_with_opportunity"] + m["supported_waiting_for_caps"] == m["pairs_supported"]
    assert m["pairs_with_match"] == m["opp_matched"] <= m["pairs_with_opportunity"]
    # Opportunities: every one is open, matched or closed (expired / declined).
    assert m["pairs_with_opportunity"] == (
        m["opp_open_end"] + m["opp_matched"] + m["opp_closed_expired"] + m["opp_closed_declined"]
    )
    # Participations: two per opportunity; a match needs both interested.
    assert m["part_total"] == 2 * m["pairs_with_opportunity"]
    assert m["part_interested"] >= 2 * m["opp_matched"]
    assert m["part_interested"] + m["part_declined"] <= m["part_total"]
    assert m["people_with_match"] <= 2 * m["opp_matched"]
    assert 0 <= m["people_with_match_pct"] <= 100


def test_the_real_support_rule_decides_and_nothing_is_matched_without_support() -> None:
    run = simulate_once(SMALL, 5)
    for o in run.opps:
        assert o.pair.agg.state is SupportState.SUPPORTED
        assert o.expires - o.created == SMALL.rec.ttl_days
        if o.status == "matched":
            assert set(o.state.values()) == {"interested"}
        else:
            assert (
                "pending" in o.state.values()
                or "declined" in o.state.values()
                or o.status == "open"
            )


def test_caps_are_never_exceeded_and_pending_interest_is_never_a_match() -> None:
    capped = with_rec(SMALL, max_pending_per_person=2, max_open_per_person=3)
    run = simulate_once(capped, 11)
    assert max(run.peak_open) <= 3
    for o in run.opps:
        if o.status == "closed":
            assert o.close_reason in {"expired", "declined"}
            assert not all(s == "interested" for s in o.state.values())


def test_a_longer_ttl_gives_more_matches_with_the_same_seed() -> None:
    short = metrics_of(simulate_once(with_rec(SMALL, ttl_days=3), 2))
    long = metrics_of(simulate_once(with_rec(SMALL, ttl_days=30), 2))
    assert long["opp_matched"] >= short["opp_matched"]
    assert long["part_unanswered_at_close"] <= short["part_unanswered_at_close"] + 5


def test_too_few_cupids_support_nothing_and_so_recommend_nothing() -> None:
    m = metrics_of(simulate_once(replace(SMALL, cupids=3), 1))  # sup-1 needs 5 distinct Cupids
    assert m["pairs_supported"] == 0 and m["pairs_with_opportunity"] == 0
    assert m["people_with_match"] == 0 and m["cupids_with_connection_pct"] == 0


def test_attribution_goes_only_to_cupids_that_voted_fit_on_a_matched_pair() -> None:
    run = simulate_once(SMALL, 4)
    expected: dict[int, int] = {}
    for o in run.opps:
        if o.status == "matched":
            for cupid, fit in o.pair.votes:
                if fit:
                    expected[cupid] = expected.get(cupid, 0) + 1
    assert run.cupid_connections == expected


def test_scenario_catalogue_covers_the_requested_variations() -> None:
    names = " | ".join(s.name for s in scenarios())
    for needle in (
        "few_cupids",
        "few_candidates",
        "restrictive",
        "weekly",
        "caps 5/10",
        "caps 20/40",
        "TTL 7",
        "TTL 30",
    ):
        assert needle in names
    assert all(isinstance(s, Scenario) for s in scenarios(quick=True))


def test_quick_run_writes_a_markdown_report(tmp_path: Path) -> None:
    out = tmp_path / "sim.md"
    assert main(["--quick", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "Embudo" in text and "Atribución" in text and "| base |" in text
