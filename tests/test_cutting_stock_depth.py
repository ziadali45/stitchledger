"""Cutting-stock depth: greedy gap, waste per lay, remnant forecast,
and the minimum-remnant trade-off.

Seeded rolls 21m/39m/39m at a 10m lay for 5 lays: the exact plan
takes 1+2+2 lays leaving remnants 11/19/19 and strands nothing,
while best-fit greedy takes the 21m roll fully (remnant 1) then a
39m roll fully (remnant 9), stranding 10m across fewer rolls.
Refusing remnants below 15m makes the 21m roll unusable and caps
each 39m roll at 2 lays, so avoiding the 11m below-threshold
remnant costs one lay of shortfall.
"""

from __future__ import annotations

import itertools
import random
import sqlite3
from decimal import Decimal

from tests.conftest import Cli, inspect_roll_ok, refused_call

from stitchledger.domain_cutting_stock import cutting_stock_analysis, plan_cutting_stock

BOARD = "fabric cutting-stock-plan"


def make_roll(factory: Cli, code: str, metres: str) -> None:
    factory.fabric_roll(code, shade_lot="S1", length_m=metres, received_date="2026-01-10")
    inspect_roll_ok(factory, code, metres)


def seeded(factory: Cli) -> None:
    make_roll(factory, "R-A", "21")
    make_roll(factory, "R-B", "39")
    make_roll(factory, "R-C", "39")


def table_counts(factory: Cli) -> dict[str, int]:
    queries = {
        "audit_log": "SELECT COUNT(*) FROM audit_log",
        "fabric_rolls": "SELECT COUNT(*) FROM fabric_rolls",
        "reservations": "SELECT COUNT(*) FROM reservations",
        "remnants": "SELECT COUNT(*) FROM remnants",
    }
    with sqlite3.connect(factory.db_path) as conn:
        return {table: conn.execute(query).fetchone()[0] for table, query in queries.items()}


def test_cli_depth_and_min_remnant_simulation_write_nothing(factory: Cli) -> None:
    seeded(factory)
    before = table_counts(factory)
    payload = factory.ok(
        BOARD, fabric_code="FAB-1", colour="navy", lay_length_m="10",
        lays_required=5, min_remnant_m="15",
    )
    assert table_counts(factory) == before
    assert payload["verdict"] == "covered"
    assert payload["min_remnant_m"] == "15"
    assert [(row["roll"], row["lays"]) for row in payload["rolls"]] == [
        ("R-A", 1), ("R-B", 2), ("R-C", 2),
    ]
    analysis = payload["analysis"]
    assert analysis["metrics"] == {
        "lays_planned": 5, "opened_m": "99", "marker_m": "50",
        "end_loss_total_m": "0", "used_m": "50", "stranded_m": "0",
        "reusable_m": "49", "waste_m": "0", "waste_per_lay_m": "0.0000",
        "marker_utilisation_pct": "50.51",
    }
    comparison = analysis["method_comparison"]
    assert comparison["exact_roll_limit"] == 20
    assert comparison["usable_rolls"] == 3
    assert comparison["optimality"] == "certified_exact"
    assert comparison["assignment_bound"] == 48
    assert comparison["rolls_lower_bound_for_planned_lays"] == 2
    assert comparison["greedy"]["stranded_m"] == "10"
    assert comparison["greedy"]["rolls_opened"] == 2
    assert comparison["greedy_gap"] == {
        "shortfall_lays": 0, "stranded_m": "10", "rolls_opened": -1, "used_m": "0",
    }
    assert comparison["greedy_optimal"] is False
    forecast = analysis["remnant_forecast"]
    assert forecast["remnants_generated"] == 3
    assert forecast["reusable_remnants"] == 3
    assert forecast["future_lays_from_remnants"] == 3
    assert forecast["leftover_after_future_lays_m"] == "19"
    assert forecast["keepable_m"] == "38"
    assert forecast["below_min_remnant_m"] == "11"
    assert forecast["rolls"][0]["below_min_remnant"] is True
    assert forecast["rolls"][0]["marker_utilisation_pct"] == "47.62"
    simulation = payload["min_remnant_simulation"]
    assert simulation["baseline"]["below_min_remnant_m"] == "11"
    assert simulation["simulated"]["lays_planned"] == 4
    assert simulation["simulated"]["below_min_remnant_m"] == "0"
    assert simulation["simulated_minus_baseline"] == {
        "shortfall_lays": 1, "rolls_opened": -1, "opened_m": "-21",
        "stranded_m": "0", "below_min_remnant_m": "-11", "keepable_m": "0",
    }
    assert [row["roll"] for row in simulation["simulated_rolls"]] == ["R-B", "R-C"]


def test_cli_without_threshold_has_no_simulation(factory: Cli) -> None:
    seeded(factory)
    payload = factory.ok(
        BOARD, fabric_code="FAB-1", colour="navy", lay_length_m="10", lays_required=5
    )
    assert payload["min_remnant_m"] == "0"
    assert "min_remnant_simulation" not in payload
    forecast = payload["analysis"]["remnant_forecast"]
    assert forecast["keepable_threshold_m"] == "10"
    assert forecast["below_min_remnant_m"] == "0"


def test_cli_refuses_negative_min_remnant(factory: Cli) -> None:
    seeded(factory)
    payload = factory.unusable(
        BOARD, fabric_code="FAB-1", colour="navy", lay_length_m="10",
        lays_required=5, min_remnant_m="-1",
    )
    assert isinstance(payload, dict)
    assert payload["error"] == "out_of_range"


def brute_force_objective(
    rolls: list[Decimal], lay_m: Decimal, lays_required: int
) -> tuple[int, Decimal, int, Decimal, Decimal]:
    """Independent oracle: enumerate every lay assignment outright."""
    best = None
    ranges = [range(int(free // lay_m) + 1) for free in rolls]
    for assignment in itertools.product(*ranges):
        planned = sum(assignment)
        if planned > lays_required:
            continue
        remnants = [free - lay_m * lays for free, lays in zip(rolls, assignment, strict=True)]
        opened = [remnant for lays, remnant in zip(assignment, remnants, strict=True) if lays]
        objective = (
            lays_required - planned,
            sum((r for r in opened if Decimal(0) < r < lay_m), Decimal(0)),
            len(opened),
            -sum((r for r in opened if r >= lay_m), Decimal(0)),
            lay_m * planned,
        )
        if best is None or objective < best:
            best = objective
    assert best is not None
    return best


def test_exact_plan_matches_brute_force_oracle_on_small_cases() -> None:
    rng = random.Random(20261227)
    for _case in range(40):
        rolls = [Decimal(rng.randrange(8, 64)) for _ in range(rng.randrange(1, 6))]
        lay_m = Decimal(rng.choice([6, 8, 10]))
        lays_required = rng.randrange(1, 9)
        candidates = [(f"R-{index}", "S1", free) for index, free in enumerate(rolls)]
        usable = [free for free in rolls if free >= lay_m]
        analysis = cutting_stock_analysis(candidates, lay_m, lays_required)
        assert analysis.plan.method == "exact_search"
        assert analysis.plan.objective() == brute_force_objective(usable, lay_m, lays_required)
        # Greedy can tie the exact objective, never beat it.
        assert analysis.comparison.greedy.objective() >= analysis.plan.objective()


def test_beyond_exact_bound_greedy_gap_is_uncertified() -> None:
    many = [(f"R-{index:02d}", "S1", Decimal(39)) for index in range(25)]
    analysis = cutting_stock_analysis(many, Decimal(10), 6, Decimal(0), Decimal(15))
    assert analysis.plan.method == "best_fit_greedy"
    comparison = analysis.comparison.payload()
    assert comparison["exact_available"] is False
    assert comparison["optimality"] == "greedy_uncertified"
    assert comparison["exact"] is None
    assert comparison["greedy_gap"] is None
    assert comparison["greedy_optimal"] is None
    # Constrained greedy steps each 39m roll back to 2 lays (19m
    # remnant) rather than stranding a 9m remnant below threshold.
    assert analysis.simulation is not None
    simulated = analysis.simulation.simulated
    assert simulated.lays_planned == 6
    assert len(simulated.cuts) == 3
    assert all(cut.remnant_m == Decimal(19) for cut in simulated.cuts)


def test_end_loss_trim_counts_in_waste_per_lay() -> None:
    candidates = [("R-A", "S1", Decimal(62))]
    analysis = cutting_stock_analysis(candidates, Decimal(10), 5, Decimal("0.5"))
    metrics = analysis.payload()["metrics"]
    # Effective lay 10.5m: remnant 9.5m stranded, trim 2.5m, waste 12m.
    assert metrics["end_loss_total_m"] == "2.5"
    assert metrics["waste_m"] == "12.0"
    assert metrics["waste_per_lay_m"] == "2.4000"
    assert metrics["marker_utilisation_pct"] == "80.65"
    row = analysis.payload()["remnant_forecast"]["rolls"][0]
    assert row["waste_m"] == "12.0"
    assert row["future_lays"] == 0


def test_no_plannable_lay_states_null_per_lay_figures() -> None:
    analysis = cutting_stock_analysis([("R-A", "S1", Decimal(9))], Decimal(10), 3)
    metrics = analysis.payload()["metrics"]
    assert metrics["lays_planned"] == 0
    assert metrics["waste_per_lay_m"] is None
    assert metrics["marker_utilisation_pct"] is None


def test_analysis_refuses_unusable_inputs() -> None:
    candidates = [("R-A", "S1", Decimal(50))]
    for args in (
        (candidates, Decimal("NaN"), 5),
        (candidates, Decimal(10), 5, Decimal("Infinity")),
        (candidates, Decimal(10), 5, Decimal(0), Decimal(-1)),
        ([("R-A", "S1", Decimal("NaN"))], Decimal(10), 5),
    ):
        error = refused_call(cutting_stock_analysis, *args)
        assert error.code == "out_of_range"
    error = refused_call(plan_cutting_stock, candidates, Decimal("Infinity"), 5)
    assert error.code == "out_of_range"
