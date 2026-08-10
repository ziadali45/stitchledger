"""Trim optimisation depth: exact cents, lead times, oracle-checked."""

from __future__ import annotations

import itertools
import random
from datetime import date, timedelta

from tests.conftest import Cli, second_order, trim_stock

from stitchledger.domain_trim_plan import Demand, Source, optimise_plan


def _substitute(factory: Cli, surplus: int, cost: str = "0.10") -> None:
    factory.style("ST-200", name="Spare tee", category="knit_top", smv_minutes="10")
    factory.create(
        "bom-line",
        style_id="ST-200",
        item_kind="trim",
        item_code="LBL-2",
        consumption="1",
        unit="piece",
        unit_cost_cents=cost,
    )
    factory.create(
        "trim-stock",
        "TRM-2",
        item_code="LBL-2",
        description="LBL-2",
        quantity=surplus,
        unit="piece",
        unit_cost_cents=cost,
    )


def _optimise(factory: Cli, **terms: object) -> dict:
    result = factory.refused("fabric trim-queue", item_code="LBL-1", optimise=True, **terms)
    return result["optimisation"]


def test_optimise_covers_shortage_with_substitution_exact_cents(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    _substitute(factory, 1200)
    plan = _optimise(
        factory, shortage_penalty_cents=50, substitution_premium_cents=3, as_of="2026-03-01"
    )
    # Own 600 free to the earliest order; 900 substituted at the
    # candidate's 10c BOM cost plus the stated 3c premium.
    assert plan["total_shortfall"] == 0
    assert plan["source_cost_cents"] == 900 * 13
    assert plan["objective_cents"] == 11700
    assert plan["baseline_shortfall"] == 900
    assert plan["baseline_objective_cents"] == 900 * 50
    assert plan["saving_cents"] == 45000 - 11700
    assert plan["optimised_verdict"] == "covered"
    rows = {row["purchase_order"]: row for row in plan["rows"]}
    assert [(s["source"], s["quantity"]) for s in rows["PO-1"]["sources"]] == [
        ("own_stock:piece", 600),
        ("substitution:LBL-2", 400),
    ]
    assert [(s["source"], s["quantity"]) for s in rows["PO-2"]["sources"]] == [
        ("substitution:LBL-2", 500)
    ]
    sources = {row["source"]: row for row in plan["sources"]}
    assert sources["substitution:LBL-2"]["capacity"] == 1200
    assert sources["substitution:LBL-2"]["used"] == 900
    assert sources["substitution:LBL-2"]["unit_cost_cents"] == 13


def test_lead_time_bars_substitution_from_early_order(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    _substitute(factory, 1200)
    # Lands 2026-04-10: too late for PO-1 (ships 04-01), in time for
    # PO-2 (04-15), so PO-1 stays short 400 despite the surplus.
    plan = _optimise(
        factory, shortage_penalty_cents=50, substitution_lead_days=40, as_of="2026-03-01"
    )
    assert plan["total_shortfall"] == 400
    assert plan["objective_cents"] == 500 * 10 + 400 * 50
    rows = {row["purchase_order"]: row for row in plan["rows"]}
    assert rows["PO-1"]["shortfall"] == 400
    assert rows["PO-1"]["state"] == "partial"
    assert rows["PO-2"]["shortfall"] == 0
    sources = {row["source"]: row for row in plan["sources"]}
    assert sources["substitution:LBL-2"]["available_date"] == "2026-04-10"
    assert sources["substitution:LBL-2"]["used"] == 500


def test_incoming_and_substitution_priced_against_each_other(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    _substitute(factory, 1200)
    # Incoming at the 10c BOM cost lands 04-10 (PO-2 only);
    # substitution at 10c + 5c premium is available now. The optimum
    # substitutes PO-1's gap and buys PO-2's, not the reverse.
    plan = _optimise(
        factory,
        shortage_penalty_cents=50,
        substitution_premium_cents=5,
        incoming=900,
        incoming_lead_days=40,
        as_of="2026-03-01",
    )
    assert plan["total_shortfall"] == 0
    assert plan["source_cost_cents"] == 400 * 15 + 500 * 10
    rows = {row["purchase_order"]: row for row in plan["rows"]}
    assert [
        (s["source"], s["quantity"], s["unit_cost_cents"]) for s in rows["PO-2"]["sources"]
    ] == [("incoming", 500, 10)]
    sources = {row["source"]: row for row in plan["sources"]}
    assert sources["incoming"]["used"] == 500
    assert sources["incoming"]["unused"] == 400
    assert sources["incoming"]["unit_cost_cents"] is None


def test_shortage_kept_when_covering_costs_more_than_penalty(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    _substitute(factory, 1200)
    plan = _optimise(factory, shortage_penalty_cents=5, as_of="2026-03-01")
    # Substitution at 10c against a 5c penalty: staying short is the
    # optimum, exactly the baseline, and nothing is drawn.
    assert plan["total_shortfall"] == 900
    assert plan["objective_cents"] == plan["baseline_objective_cents"] == 4500
    assert plan["saving_cents"] == 0
    assert plan["source_cost_cents"] == 0


def test_optimise_terms_refused_without_flag_or_penalty(factory: Cli) -> None:
    trim_stock(factory, 600)
    factory.refused(
        "fabric trim-queue",
        item_code="LBL-1",
        optimise=True,
        expect=2,
        error="optimisation_needs_penalty",
    )
    factory.refused(
        "fabric trim-queue",
        item_code="LBL-1",
        shortage_penalty_cents=50,
        expect=2,
        error="optimisation_terms_without_optimise",
    )
    factory.refused(
        "fabric trim-queue",
        item_code="LBL-1",
        optimise=True,
        shortage_penalty_cents=50,
        incoming_lead_days=-1,
        expect=2,
        error="out_of_range",
    )


def test_optimise_writes_nothing_and_absent_without_flag(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    _substitute(factory, 1200)
    _optimise(factory, shortage_penalty_cents=50, as_of="2026-03-01")
    after = factory.refused("fabric trim-queue", item_code="LBL-1")
    assert "optimisation" not in after
    assert after["stock"] == 600
    assert after["total_shortfall"] == 900
    assert [(row["purchase_order"], row["allocated"]) for row in after["rows"]] == [
        ("PO-1", 600),
        ("PO-2", 0),
    ]


def _brute_force(
    demands: list[Demand], sources: list[Source], penalty: int
) -> tuple[int, tuple[int, ...]]:
    """Enumerate every feasible split; return (objective, shortage)."""
    best: tuple[int, tuple[int, ...]] | None = None
    options = []
    for demand in demands:
        eligible = [i for i, source in enumerate(sources) if source.eligible(demand)]
        splits = [
            dict(zip(eligible, combo, strict=True))
            for combo in itertools.product(range(demand.required + 1), repeat=len(eligible))
            if sum(combo) <= demand.required
        ]
        options.append(splits or [{}])
    for choice in itertools.product(*options):
        used = [0] * len(sources)
        objective = 0
        shortage = []
        for demand, split in zip(demands, choice, strict=True):
            short = demand.required - sum(split.values())
            shortage.append(short)
            objective += short * penalty
            for index, qty in split.items():
                used[index] += qty
                objective += qty * sources[index].cost_for(demand)
        if any(used[i] > sources[i].capacity for i in range(len(sources))):
            continue
        # Tie-break as stated: shortage falls on later orders first,
        # so the shortage vector is lexicographically smallest.
        key = (objective, tuple(shortage))
        if best is None or key < best:
            best = (objective, tuple(shortage))
    assert best is not None
    return best


def test_optimiser_matches_brute_force_oracle() -> None:
    rng = random.Random(20261227)
    base = date(2026, 3, 1)
    for _case in range(60):
        demands = [
            Demand(
                po_id=i,
                purchase_order=f"PO-{i}",
                ship_date=(base + timedelta(days=rng.choice([5, 15, 30]))).isoformat(),
                item_code="LBL-1",
                item_kind=rng.choice(["trim", "label"]),
                required=rng.randint(1, 4),
                unit="piece",
                unit_cost_cents=rng.choice([5, 10, 20]),
            )
            for i in range(rng.randint(1, 4))
        ]
        sources = [
            Source(
                key=f"s{i}",
                kind="substitution" if i else "own_stock",
                item_code=f"IT-{i}",
                unit="piece",
                capacity=rng.randint(0, 5),
                unit_cost_cents=rng.choice([0, 3, 10, 25, None]),
                available=None if i == 0 else base + timedelta(days=rng.choice([0, 10, 20])),
                item_kind=None if rng.random() < 0.5 else rng.choice(["trim", "label"]),
            )
            for i in range(rng.randint(1, 4))
        ]
        penalty = rng.choice([4, 12, 40])
        plan = optimise_plan(demands, sources, penalty)
        objective, shortage = _brute_force(demands, sources, penalty)
        assert plan.objective_cents == objective, (demands, sources, penalty)
        assert plan.shortage == shortage, (demands, sources, penalty)
        # Flows respect capacities and demand totals exactly.
        for index, source in enumerate(sources):
            assert sum(q for s, _o, q in plan.flows if s == index) <= source.capacity
        for order, demand in enumerate(demands):
            drawn = sum(q for _s, o, q in plan.flows if o == order)
            assert drawn + plan.shortage[order] == demand.required
