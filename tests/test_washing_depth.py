"""Wash scheduling: changeover-optimal sequencing, totals, deadlines.

The oracle re-derives the changeover tiers and batch arithmetic from
the stated rules and brute-forces every permutation, so the exact
scheduler is checked against an independent optimum, not itself.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise, permutations

from tests.conftest import Cli

# recipe code -> (process, chemical, cycle, liquor ratio, dose, temp)
RECIPES = {
    "WR-ENZ": ("enzyme", "cellulase", 45, "8", "2.5", 60),
    "WR-ENZ2": ("enzyme", "cellulase", 40, "8", "2", 60),
    "WR-BLE": ("bleach", "hypochlorite", 30, "6", "4", 40),
    "WR-SOF": ("softener", "softener_x", 20, "5", "1", 30),
}
# (batch, recipe, garment kg) in planned order, deliberately scrambled.
BATCHES = [
    ("WB-1", "WR-BLE", "100"),
    ("WB-2", "WR-ENZ", "250"),
    ("WB-3", "WR-SOF", "100"),
    ("WB-4", "WR-ENZ", "200"),
    ("WB-5", "WR-ENZ2", "150"),
    ("WB-6", "WR-BLE", "50"),
]
INCOMPATIBLE = {
    frozenset(pair)
    for pair in (("bleach", "enzyme"), ("bleach", "silicone"), ("stone", "silicone"))
}
FACTOR = {"none": "0", "minor": "0.25", "medium": "0.5", "full": "1", "incompatible": "1.5"}


def q(value: Decimal, places: str) -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def seed_recipes(cli: Cli) -> None:
    for code, (process, chemical, cycle, ratio, dose, temp) in RECIPES.items():
        cli.wash_recipe(
            code,
            process=process,
            chemical_name=chemical,
            cycle_minutes=cycle,
            liquor_ratio=ratio,
            dose_g_per_litre=dose,
            temp_c=temp,
        )


def oracle_changeover(prev: tuple, following: tuple) -> tuple[Decimal, Decimal, str]:
    """Tier from the stated rules; full changeover 30 min / 500 flush litres."""
    if prev[1] == following[1]:
        kind = "none"
    elif frozenset((RECIPES[prev[1]][0], RECIPES[following[1]][0])) in INCOMPATIBLE:
        kind = "incompatible"
    else:
        same_process = RECIPES[prev[1]][0] == RECIPES[following[1]][0]
        same_chemical = RECIPES[prev[1]][1] == RECIPES[following[1]][1]
        kind = (
            "minor"
            if same_process and same_chemical
            else ("medium" if same_process or same_chemical else "full")
        )
    factor = Decimal(FACTOR[kind])
    return q(Decimal(30) * factor, "0.01"), q(Decimal(500) * factor, "0.01"), kind


def oracle_amounts(batch: tuple) -> tuple[Decimal, Decimal, Decimal]:
    _process, _chemical, _cycle, ratio, dose, temp = RECIPES[batch[1]]
    raw_liquor = Decimal(batch[2]) * Decimal(ratio)
    return (
        q(raw_liquor, "0.1"),
        q(raw_liquor * Decimal(dose) / 1000, "0.001"),
        q(raw_liquor * Decimal(max(temp - 20, 0)) * Decimal("4.186") / 3600, "0.01"),
    )


def test_schedule_matches_brute_force_oracle(factory: Cli) -> None:
    seed_recipes(factory)
    for code, recipe, weight in BATCHES:
        factory.wash_batch(code, recipe_id=recipe, quantity=100, garment_weight_kg=weight)

    best = min(
        permutations(BATCHES),
        key=lambda seq: (
            sum((oracle_changeover(a, b)[0] for a, b in pairwise(seq)), Decimal(0)),
            sum((oracle_changeover(a, b)[1] for a, b in pairwise(seq)), Decimal(0)),
            tuple(batch[0] for batch in seq),
        ),
    )
    plan = factory.ok("wash schedule")
    assert plan["verdict"] == "scheduled"
    assert plan["method"] == "exact"
    assert plan["sequence"] == [batch[0] for batch in best]
    changeover = sum((oracle_changeover(a, b)[0] for a, b in pairwise(best)), Decimal(0))
    flush = sum((oracle_changeover(a, b)[1] for a, b in pairwise(best)), Decimal(0))
    assert Decimal(plan["changeover_minutes_total"]) == changeover
    assert Decimal(plan["flush_litres_total"]) == flush
    cycles = sum(RECIPES[batch[1]][2] for batch in BATCHES)
    assert Decimal(plan["makespan_minutes"]) == cycles + changeover
    assert plan["cycle_minutes_total"] == cycles
    # Baseline is the planned order; the optimum must beat it here.
    baseline = sum((oracle_changeover(a, b)[0] for a, b in pairwise(BATCHES)), Decimal(0))
    assert Decimal(plan["baseline_changeover_minutes"]) == baseline
    assert Decimal(plan["changeover_saved_minutes"]) == baseline - changeover > 0
    assert Decimal(plan["lower_bound_changeover_minutes"]) <= changeover
    assert Decimal(plan["bound_gap_minutes"]) == (
        changeover - Decimal(plan["lower_bound_changeover_minutes"])
    )

    liquor = sum((oracle_amounts(b)[0] for b in BATCHES), Decimal(0))
    chemical = sum((oracle_amounts(b)[1] for b in BATCHES), Decimal(0))
    heat = sum((oracle_amounts(b)[2] for b in BATCHES), Decimal(0))
    assert Decimal(plan["liquor_litres_total"]) == liquor
    assert Decimal(plan["water_litres_total"]) == liquor + flush
    assert Decimal(plan["chemical_kg_total"]) == chemical
    assert Decimal(plan["heat_kwh_total"]) == heat
    by_chemical: dict[str, Decimal] = {}
    for batch in BATCHES:
        name = RECIPES[batch[1]][1]
        by_chemical[name] = by_chemical.get(name, Decimal(0)) + oracle_amounts(batch)[1]
    assert {
        row["chemical_name"]: Decimal(row["chemical_kg"]) for row in plan["chemical_totals"]
    } == by_chemical

    rows = plan["rows"]
    assert Decimal(rows[0]["start_minute"]) == 0
    for prev, row in pairwise(rows):
        assert Decimal(row["start_minute"]) == (
            Decimal(prev["finish_minute"]) + Decimal(row["changeover_before_minutes"])
        )
    for row, batch in zip(rows, best, strict=True):
        assert row["batch"] == batch[0]
        assert Decimal(row["liquor_litres"]) == oracle_amounts(batch)[0]
        assert Decimal(row["capacity_utilisation_pct"]) == q(
            Decimal(batch[2]) * 100 / Decimal(300), "0.01"
        )
        assert row["late"] is False
    assert plan["late_batches"] == [] and plan["slack_minutes"] is None
    # Simulation only: rerunning is identical and nothing left planned.
    assert factory.ok("wash schedule") == plan
    assert factory.ok("wash board")["planned_pieces"] == 600


def test_deadline_names_late_batches_and_outranks_tie_break(factory: Cli) -> None:
    factory.wash_recipe("WR-ENZ", cycle_minutes=10)
    factory.wash_recipe("WR-BLE", process="bleach", chemical_name="hypochlorite", cycle_minutes=10)
    factory.wash_batch("WB-A", recipe_id="WR-BLE", quantity=10, garment_weight_kg="100")
    factory.wash_batch("WB-B", recipe_id="WR-ENZ", quantity=10, garment_weight_kg="100")
    factory.wash_batch("WB-C", recipe_id="WR-ENZ", quantity=10, garment_weight_kg="100")
    # No deadline: both groupings cost one incompatible changeover (45),
    # so the code tie-break puts the bleach batch first.
    assert factory.ok("wash schedule")["sequence"] == ["WB-A", "WB-B", "WB-C"]
    # Deadline 60: bleach first finishes 10/65/75 (two late); enzymes
    # first finishes 10/20/75 (one late), so lateness wins the order.
    late = factory.negative("wash", "schedule", deadline_minutes=60)
    assert late["verdict"] == "late"
    assert late["sequence"] == ["WB-B", "WB-C", "WB-A"]
    assert late["late_batches"] == [
        {"batch": "WB-A", "finish_minute": "75.00", "lateness_minutes": "15.00"}
    ]
    assert late["late_count"] == 1
    assert Decimal(late["total_lateness_minutes"]) == Decimal("15.00")
    assert Decimal(late["slack_minutes"]) == Decimal("-15.00")
    assert late["baseline_late_count"] == 2
    assert [row["late"] for row in late["rows"]] == [False, False, True]
    # Finishing exactly at the deadline is on time, with zero slack.
    on_time = factory.ok("wash schedule", deadline_minutes=75)
    assert on_time["verdict"] == "scheduled"
    assert on_time["late_batches"] == []
    assert Decimal(on_time["slack_minutes"]) == 0


def test_over_capacity_named_and_excluded_not_split(factory: Cli) -> None:
    factory.wash_recipe("WR-ENZ")
    factory.wash_batch("WB-SMALL", recipe_id="WR-ENZ", quantity=10, garment_weight_kg="100")
    factory.wash_batch("WB-BIG", recipe_id="WR-ENZ", quantity=10, garment_weight_kg="350")
    factory.wash_batch("WB-RUN", recipe_id="WR-ENZ", quantity=10, garment_weight_kg="100")
    factory.ok("wash-batch transition", key="WB-RUN", to="running")
    plan = factory.negative("wash", "schedule")
    assert plan["verdict"] == "over_capacity"
    assert plan["sequence"] == ["WB-SMALL"]
    assert plan["running_batches_excluded"] == 1
    assert plan["unschedulable"] == [
        {
            "batch": "WB-BIG",
            "recipe_code": "WR-ENZ",
            "reason": "exceeds_machine_capacity",
            "garment_weight_kg": "350",
            "machine_capacity_kg": "300",
            "excess_kg": "50.000",
        }
    ]
    assert Decimal(plan["total_garment_weight_kg"]) == Decimal("100.000")
    # A larger machine takes both; same recipe, zero changeover, and
    # the code tie-break orders WB-BIG before WB-SMALL.
    bigger = factory.ok("wash schedule", machine_capacity_kg="400")
    assert bigger["sequence"] == ["WB-BIG", "WB-SMALL"]
    assert Decimal(bigger["changeover_minutes_total"]) == 0
    assert bigger["changeover_kinds"] == {"none": 1}


def test_empty_schedule_and_invalid_parameters(factory: Cli) -> None:
    empty = factory.negative("wash", "schedule")
    assert empty["verdict"] == "empty"
    assert empty["rows"] == [] and empty["sequence"] == []
    assert Decimal(empty["makespan_minutes"]) == 0
    assert Decimal(empty["water_litres_total"]) == 0
    for fields in (
        {"machine_capacity_kg": "0"},
        {"deadline_minutes": -1},
        {"changeover_minutes": -5},
        {"flush_litres": "-1"},
    ):
        refused = factory.refused("wash schedule", expect=2, **fields)
        assert refused["error"] == "out_of_range", fields


def test_heuristic_groups_recipes_beyond_exact_limit(factory: Cli) -> None:
    factory.wash_recipe("WR-ENZ", cycle_minutes=10)
    factory.wash_recipe("WR-BLE", process="bleach", chemical_name="hypochlorite", cycle_minutes=10)
    for index in range(14):
        factory.wash_batch(
            f"WB-{index + 1:02d}",
            recipe_id="WR-ENZ" if index % 2 == 0 else "WR-BLE",
            quantity=10,
            garment_weight_kg="10",
        )
    plan = factory.ok("wash schedule")
    assert plan["method"] == "heuristic"
    assert sorted(plan["sequence"]) == [f"WB-{index + 1:02d}" for index in range(14)]
    recipes = [row["recipe_code"] for row in plan["rows"]]
    assert recipes[:7] == [recipes[0]] * 7 and recipes[7:] == [recipes[-1]] * 7
    assert recipes[0] != recipes[-1]
    # One incompatible changeover joins the two recipe groups.
    assert plan["changeover_kinds"] == {"none": 12, "incompatible": 1}
    assert Decimal(plan["changeover_minutes_total"]) == Decimal("45.00")
    assert Decimal(plan["makespan_minutes"]) == Decimal("185.00")
    assert Decimal(plan["bound_gap_minutes"]) == 0
