"""Fast checks of the in-memory evaluations simulator (no database)."""

from pathlib import Path

import pytest

from cupid_api.devtools.evaluations.simulate import (
    BASE,
    COMMUNITIES,
    build_world,
    main,
    metrics_of,
    rule_a,
    rule_b,
    rule_c,
    rule_d,
    scenario_table,
    simulate_once,
)
from cupid_api.modules.evaluations.domain.model import SupportState
from cupid_api.modules.evaluations.domain.policy import PRESETS


def test_world_is_deterministic_and_respects_caps() -> None:
    a = build_world(COMMUNITIES["30×10"], 7)
    b = build_world(COMMUNITIES["30×10"], 7)
    assert (a.pairs, a.q, a.good) == (b.pairs, b.q, b.good)
    assert len(set(a.pairs)) == len(a.pairs)
    assert all(x < y for x, y in a.pairs)
    degree = [0] * 30
    for x, y in a.pairs:
        degree[x] += 1
        degree[y] += 1
    assert max(degree) <= 30
    assert a.targets and all(not a.good[i] for i in a.targets)


def test_run_is_reproducible_and_consistent() -> None:
    w = build_world(COMMUNITIES["30×10"], 3)
    m1 = metrics_of(simulate_once(w, rule_d(BASE), rounds=30))
    m2 = metrics_of(simulate_once(w, rule_d(BASE), rounds=30))
    assert m1 == m2
    total = sum(
        m1[k] for k in ("supported", "not_supported", "inconclusive", "collecting", "pending")
    )
    assert total == m1["pairs"]
    assert m1["supported"] > 0 and m1["not_supported"] > 0


def test_small_community_cannot_reach_minimum() -> None:
    # 3 Cupids can never give 5 evaluations to a pair; the small-community preset can decide.
    w = build_world(COMMUNITIES["10×3"], 1)
    big = metrics_of(simulate_once(w, rule_d(BASE), rounds=40))
    small = metrics_of(simulate_once(w, rule_d(PRESETS["small-community"].support), rounds=40))
    assert big["supported"] + big["not_supported"] + big["inconclusive"] == 0
    assert small["supported"] + small["not_supported"] > 0


def test_early_stop_uses_fewer_assignments() -> None:
    w = build_world(COMMUNITIES["30×10"], 5)
    stop = simulate_once(w, rule_d(BASE), rounds=40, early_stop=True)
    full = simulate_once(w, rule_d(BASE), rounds=40, early_stop=False)
    assert stop.assignments < full.assignments


def test_coordinated_group_raises_targeted_support() -> None:
    w = build_world(COMMUNITIES["100×20"], 2)
    honest = metrics_of(
        simulate_once(w, rule_d(PRESETS["small-community"].support), "honest", rounds=40)
    )
    coord = metrics_of(
        simulate_once(w, rule_d(PRESETS["small-community"].support), "coordinated", rounds=40)
    )
    assert coord["target_supported"] >= honest["target_supported"]


@pytest.mark.parametrize("rule", [rule_a(5, 0.6, 15), rule_b(0.6, 1.0, 15), rule_c(5, 0.6, 15)])
def test_alternative_rules_run(rule) -> None:  # type: ignore[no-untyped-def]
    w = build_world(COMMUNITIES["30×10"], 1)
    out = simulate_once(w, rule, rounds=30)
    assert any(s is not SupportState.PENDING for s in out.state)


def test_scenario_table_lists_the_statement_cases() -> None:
    table = scenario_table({"base": BASE})
    for case in ("5/5", "4/1", "3/3", "1/9", "15/15"):
        assert case in table


def test_quick_report_cli(tmp_path: Path) -> None:
    out = tmp_path / "r.md"
    assert main(["--quick", "--seed", "11", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "### 8." in text and "Reglas A, B, C y D" in text and "Cuatro configuraciones" in text
    assert "ARTIFICIAL" in text
