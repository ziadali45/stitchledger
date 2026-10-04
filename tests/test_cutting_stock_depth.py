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

from stitchledger.domain_cutting_stock import plan_cutting_stock
from stitchledger.domain_cutting_stock_analysis import cutting_stock_analysis
from stitchledger.domain_cutting_stock_pooled import OrderDemand, parse_pooled_orders
from stitchledger.domain_cutting_stock_pooled_simulation import pooled_cutting_simulation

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
        BOARD,
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=5,
        min_remnant_m="15",
    )
    assert table_counts(factory) == before
    assert payload["verdict"] == "covered"
    assert payload["min_remnant_m"] == "15"
    assert [(row["roll"], row["lays"]) for row in payload["rolls"]] == [
        ("R-A", 1),
        ("R-B", 2),
        ("R-C", 2),
    ]
    analysis = payload["analysis"]
    assert analysis["metrics"] == {
        "lays_planned": 5,
        "opened_m": "99",
        "marker_m": "50",
        "end_loss_total_m": "0",
        "used_m": "50",
        "stranded_m": "0",
        "reusable_m": "49",
        "waste_m": "0",
        "waste_per_lay_m": "0.0000",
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
        "shortfall_lays": 0,
        "stranded_m": "10",
        "rolls_opened": -1,
        "used_m": "0",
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
        "shortfall_lays": 1,
        "rolls_opened": -1,
        "opened_m": "-21",
        "stranded_m": "0",
        "below_min_remnant_m": "-11",
        "keepable_m": "0",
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
        BOARD,
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=5,
        min_remnant_m="-1",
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


# Pooled multi-order cutting: rolls 25/25/19m, orders 10mx3 and
# 7mx2. Siloed, the 10m order strands 5m on a 25m roll and the 7m
# order strands 5m on the 19m roll (waste 10m, reusable 15m).
# Pooled, each 25m roll carries one lay of each order (remnant 8m)
# and the 19m roll one 10m lay (remnant 9m): waste 0, reusable
# 25m, worth 25.00 more at 2.50/m and 25.00 less net fabric value.
def test_cli_pooled_simulation_compares_waste_and_values_remnants(factory: Cli) -> None:
    make_roll(factory, "R-A", "25")
    make_roll(factory, "R-B", "25")
    make_roll(factory, "R-C", "19")
    before = table_counts(factory)
    payload = factory.ok(
        BOARD,
        fabric_code="FAB-1",
        colour="navy",
        lay_length_m="10",
        lays_required=3,
        pooled=True,
        pooled_orders="ORD-A:10x3,ORD-B:7x2",
        remnant_value_per_m="2.50",
    )
    assert table_counts(factory) == before
    assert payload["verdict"] == "covered"
    sim = payload["pooled_simulation"]
    assert sim["verdict"] == "pooled_better"
    assert sim["optimality"] == "certified_exact"
    assert sim["remnant_boundary_m"] == "7"
    pooled_rolls = sim["pooled"]["rolls"]
    assert [(r["roll"], r["lays_by_order"], r["remnant_m"]) for r in pooled_rolls] == [
        ("R-A", {"ORD-A": 1, "ORD-B": 1}, "8"),
        ("R-B", {"ORD-A": 1, "ORD-B": 1}, "8"),
        ("R-C", {"ORD-A": 1}, "9"),
    ]
    assert sim["per_order"]["waste_m"] == "10"
    assert sim["pooled"]["waste_m"] == "0"
    assert sim["pooled"]["valuation"]["reusable_remnant_value"] == "62.50"
    assert sim["per_order"]["valuation"]["reusable_remnant_value"] == "37.50"
    assert sim["pooled"]["valuation"]["stranded_remnant_value"] == "0.00"
    assert sim["pooled_minus_per_order"] == {
        "shortfall_lays": 0,
        "waste_m": "-10",
        "waste_saved_m": "10",
        "rolls_opened": 0,
        "opened_m": "0",
        "reusable_m": "10",
        "reusable_remnant_value": "25.00",
        "net_fabric_value": "-25.00",
    }
    # Without --pooled the simulation and its args are refused, not ignored.
    for fields in ({"pooled": True}, {"pooled_orders": "ORD-A:10x3,ORD-B:7x2"}):
        refused = factory.unusable(
            BOARD, fabric_code="FAB-1", colour="navy", lay_length_m="10", lays_required=3, **fields
        )
        assert refused["error"] == "out_of_range"


def pooled_brute_force_objective(rolls, orders, end_loss):
    """Best pooled objective by enumerating every roll assignment."""
    effectives = [order.lay_length_m + end_loss for order in orders]
    boundary = min(effectives)
    per_roll = [
        [
            taken
            for taken in itertools.product(*(range(order.lays_required + 1) for order in orders))
            if sum(eff * count for eff, count in zip(effectives, taken, strict=True)) <= free
        ]
        for free in rolls
    ]
    best = None
    for assignment in itertools.product(*per_roll):
        planned = [sum(taken[i] for taken in assignment) for i in range(len(orders))]
        if any(planned[i] > orders[i].lays_required for i in range(len(orders))):
            continue
        waste = end_loss * sum(planned)
        reusable = opened = Decimal(0)
        opened_rolls = 0
        for free, taken in zip(rolls, assignment, strict=True):
            if not any(taken):
                continue
            opened_rolls += 1
            opened += free
            remnant = free - sum(eff * count for eff, count in zip(effectives, taken, strict=True))
            if Decimal(0) < remnant < boundary:
                waste += remnant
            elif remnant >= boundary:
                reusable += remnant
        objective = (
            sum(order.lays_required for order in orders) - sum(planned),
            waste,
            opened_rolls,
            -reusable,
            opened,
        )
        if best is None or objective < best:
            best = objective
    assert best is not None
    return best


def test_pooled_exact_matches_brute_force_oracle_on_small_cases() -> None:
    rng = random.Random(20261228)
    for _case in range(40):
        rolls = [Decimal(rng.randrange(8, 48)) for _ in range(rng.randrange(1, 6))]
        orders = tuple(
            OrderDemand(f"ORD-{i}", Decimal(rng.choice([6, 7, 10])), rng.randrange(1, 5))
            for i in range(rng.randrange(2, 4))
        )
        end_loss = Decimal(rng.choice(["0", "0.5"]))
        rate = Decimal("1.75")
        candidates = [(f"R-{index}", "S1", free) for index, free in enumerate(rolls)]
        sim = pooled_cutting_simulation(candidates, orders, end_loss, rate)
        usable = [free for free in rolls if free >= min(o.lay_length_m for o in orders) + end_loss]
        assert sim.exact_available
        assert sim.pooled.objective() == pooled_brute_force_objective(usable, orders, end_loss)
        # The siloed plan is a feasible pooled assignment, never better.
        assert sim.pooled.objective() <= sim.per_order.objective()
        # Valuation identity: net value is marker plus waste, priced.
        for plan in (sim.pooled, sim.per_order):
            payload = plan.payload(rate)
            marker = Decimal(payload["marker_m"])
            assert (
                Decimal(payload["valuation"]["net_fabric_value"])
                == (marker + Decimal(payload["waste_m"])) * rate
            )


def test_pooled_beyond_exact_bound_names_sequential_fallback() -> None:
    many = [(f"R-{index:02d}", "S1", Decimal(39)) for index in range(25)]
    orders = parse_pooled_orders("ORD-A:10x60,ORD-B:7x60,ORD-C:9x60")
    sim = pooled_cutting_simulation(many, orders)
    assert not sim.exact_available
    assert sim.assignment_bound > sim.payload()["exact_assignment_bound_limit"]
    assert sim.payload()["optimality"] == "sequential_uncertified"
    assert sim.pooled.method.startswith("shared_remnant_sequential_")


def test_pooled_orders_refuse_unusable_specs() -> None:
    for spec in (
        "ORD-A:10x3",
        "ORD-A:10x3,ORD-A:7x2",
        "ORD-A:10,ORD-B:7x2",
        "ORD-A:0x3,ORD-B:7x2",
        "ORD-A:10x0,ORD-B:7x2",
        "ORD-A:tenx3,ORD-B:7x2",
    ):
        assert refused_call(parse_pooled_orders, spec).code == "out_of_range"
    candidates = [("R-A", "S1", Decimal(50))]
    orders = parse_pooled_orders("ORD-A:10x3,ORD-B:7x2")
    error = refused_call(pooled_cutting_simulation, candidates, orders, Decimal(0), Decimal(-1))
    assert error.code == "out_of_range"
