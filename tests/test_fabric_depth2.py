"""Fabric depth: shade continuity across orders, remnant valuation.

The optimisation simulations ride the fabric-roll position leaf and
write nothing. Pure-function oracles brute-force every assignment /
subset on small seeded cases and compare objective metrics exactly.
"""

from __future__ import annotations

import itertools
import random
import sqlite3
from decimal import Decimal

from tests.conftest import Cli, inspect_roll_ok

from stitchledger.domain_fabric_depth import (
    OrderDemand,
    RemnantPiece,
    RollSupply,
    optimise_continuity,
    optimise_remnants,
)


def add_roll(factory: Cli, code: str, lot: str, metres: str) -> None:
    factory.fabric_roll(code, shade_lot=lot, length_m=metres)
    inspect_roll_ok(factory, code=code, metres=metres)


def snapshot(factory: Cli) -> tuple[int, int, tuple[tuple[str, str], ...]]:
    with sqlite3.connect(factory.db_path) as conn:
        return (
            conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0],
            tuple(conn.execute("SELECT code, status FROM fabric_rolls ORDER BY code")),
        )


def test_position_reassigns_mixed_order_to_one_lot(factory: Cli) -> None:
    # R-1 (S1) inspected for 600 of its 1500; S2 holds 400 + 400.
    inspect_roll_ok(factory, metres="600")
    add_roll(factory, "R-2", "S2", "400")
    add_roll(factory, "R-3", "S2", "400")
    factory.purchase_order("PO-2", quantity=500)
    # PO-1 currently mixes lots (350 S1 + 350 S2); PO-2 holds 500 S1.
    factory.reservation("RSV-1", roll_id="R-1", metres="350")
    factory.reservation("RSV-2", roll_id="R-2", metres="350")
    factory.reservation("RSV-3", po_id="PO-2", roll_id="R-1", metres="250")
    before = snapshot(factory)
    assert "depth" not in factory.ok("fabric-roll position", key="R-1")
    depth = factory.ok("fabric-roll position", key="R-1", depth=True)["depth"]

    assert depth["mode"] == "optimisation"
    assert depth["simulation_only"] is True
    continuity = depth["continuity"]
    assert continuity["method"] == "exact_branch_and_bound"
    # Only S2 can take PO-1's 700 whole; PO-2's 250 then fits S1.
    orders = {row["order"]: row for row in continuity["orders"]}
    assert orders["PO-1"]["mixed_shade"] is True
    assert orders["PO-1"]["assigned_lot"] == "S2"
    assert orders["PO-2"]["assigned_lot"] == "S1"
    assert continuity["covered_m"] == "950"
    assert continuity["unmet_m"] == "0"
    assert continuity["current_mixed_orders"] == 1
    assert continuity["planned_breaks"] == 0
    # S2 fill 400 + 300 strands 100; S1 fill 250 of 600 strands 350.
    assert continuity["waste_m"] == "450"
    assert continuity["rolls_opened"] == 3
    assert [(r["order"], r["roll"], r["metres"]) for r in continuity["plan"]] == [
        ("PO-1", "R-2", "400"),
        ("PO-1", "R-3", "300"),
        ("PO-2", "R-1", "250"),
    ]
    assert snapshot(factory) == before


def test_position_values_remnants_against_held_demand(factory: Cli) -> None:
    inspect_roll_ok(factory)  # R-1 S1, 1500
    add_roll(factory, "R-2", "S1", "1500")
    factory.reservation("RSV-1", roll_id="R-1", metres="1100")
    factory.reservation("RSV-2", roll_id="R-2", metres="500")
    factory.ok("reservation issue", key="RSV-1")
    factory.ok("reservation issue", key="RSV-2")
    for code, roll, metres in (
        ("REM-1", "R-1", "600"),
        ("REM-2", "R-1", "500"),
        ("REM-3", "R-2", "500"),
    ):
        factory.ok("remnant return", key=roll, code=code, metres=metres)
    factory.reservation("RSV-3", roll_id="R-2", metres="1000")  # held S1 demand
    before = snapshot(factory)

    depth = factory.ok("fabric-roll position", key="R-1", depth=True)["depth"]
    valuation = depth["remnant_valuation"]

    # BOM fabric FAB-1 costs 200 cents/m; the two 500 pieces cover the
    # 1000 demand exactly where largest-first strands 100.
    assert valuation["price_cents_per_m"] == "200"
    assert valuation["chosen"] == ["REM-2", "REM-3"]
    assert valuation["recovered_m"] == "1000"
    assert valuation["stranded_m"] == "0"
    assert valuation["recovered_value_cents"] == "200000"
    assert valuation["available_value_cents"] == "320000"
    assert valuation["greedy_stranded_m"] == "100"
    assert valuation["optimisation_gain_m"] == "100"
    assert valuation["optimisation_gain_value_cents"] == "20000"
    assert snapshot(factory) == before


def test_position_states_uncoverable_order_exactly(factory: Cli) -> None:
    inspect_roll_ok(factory, metres="600")
    add_roll(factory, "R-2", "S2", "400.25")
    # 700.10 held across lots; no single lot (600 / 400.25) covers it.
    factory.reservation("RSV-1", roll_id="R-1", metres="400.10")
    factory.reservation("RSV-2", roll_id="R-2", metres="300")

    continuity = factory.ok("fabric-roll position", key="R-2", depth=True)["depth"]["continuity"]

    (order,) = continuity["orders"]
    assert order["demand_m"] == "700.1"
    assert order["covered"] is False
    assert order["assigned_lot"] == ""
    assert order["unmet_m"] == "700.1"
    assert continuity["covered_m"] == "0"
    assert continuity["plan"] == []


def oracle_continuity(rolls, orders):
    """Brute-force objective key over every order-to-lot assignment."""
    lots = sorted({r.shade_lot for r in rolls})
    best = None
    for choice in itertools.product([*lots, None], repeat=len(orders)):
        assignment = dict(zip((o.order for o in orders), choice, strict=True))
        lot_demand: dict[str, Decimal] = {}
        covered, breaks = Decimal(0), 0
        for order in orders:
            lot = assignment[order.order]
            if lot is None:
                continue
            lot_demand[lot] = lot_demand.get(lot, Decimal(0)) + order.demand_m
            covered += order.demand_m
            if order.locked_lots and (len(order.locked_lots) > 1 or lot not in order.locked_lots):
                breaks += 1
        waste, opened, feasible = Decimal(0), 0, True
        for lot, demand in lot_demand.items():
            supply = sorted(r.supply_m for r in rolls if r.shade_lot == lot)
            if demand > sum(supply, Decimal(0)):
                feasible = False
                break
            remaining = demand
            for roll_m in supply:
                if remaining <= 0:
                    break
                take = min(remaining, roll_m)
                remaining -= take
                opened += 1
                if take < roll_m:
                    waste += roll_m - take
        if not feasible:
            continue
        key = (-covered, breaks, waste, opened, tuple(c or "" for c in choice))
        if best is None or key < best[0]:
            best = (key, assignment)
    return best


def test_continuity_matches_brute_force_oracle() -> None:
    rng = random.Random(20261227)
    for _case in range(60):
        rolls = [
            RollSupply(
                f"R-{i}", rng.choice(["S1", "S2", "S3"]), Decimal(rng.randrange(50, 900)) / 2
            )
            for i in range(rng.randrange(1, 7))
        ]
        orders = [
            OrderDemand(
                f"PO-{i}",
                Decimal(rng.randrange(50, 1200)) / 2,
                locked_lots=(rng.choice(["S1", "S2"]),) if rng.random() < 0.3 else (),
            )
            for i in range(rng.randrange(1, 6))
        ]
        result = optimise_continuity(rolls, orders)
        (key, assignment) = oracle_continuity(rolls, sorted(orders, key=lambda o: o.order))
        assert dict(result.assignment) == assignment
        assert (-result.covered_m, result.breaks, result.waste_m, result.rolls_opened) == key[:4]
        # Plan rows never take more than a roll supplies.
        taken: dict[str, Decimal] = {}
        for _order, roll, _lot, metres, _remaining in result.plan:
            taken[roll] = taken.get(roll, Decimal(0)) + metres
        supply = {r.code: r.supply_m for r in rolls}
        assert all(metres <= supply[roll] for roll, metres in taken.items())


def test_remnants_match_brute_force_oracle() -> None:
    rng = random.Random(97)
    for _case in range(60):
        pieces = [
            RemnantPiece(f"REM-{i}", rng.choice(["S1", "S2"]), Decimal(rng.randrange(10, 700)) / 4)
            for i in range(rng.randrange(0, 10))
        ]
        demand = {
            "S1": Decimal(rng.randrange(0, 900)) / 2,
            "S2": Decimal(rng.randrange(0, 900)) / 2,
        }
        result = optimise_remnants(pieces, demand)
        recovered = stranded = Decimal(0)
        chosen: tuple[str, ...] = ()
        for lot in ("S1", "S2"):
            lot_pieces = [p for p in pieces if p.shade_lot == lot]
            best = None
            for size in range(len(lot_pieces) + 1):
                for subset in itertools.combinations(lot_pieces, size):
                    metres = sum((p.metres for p in subset), Decimal(0))
                    rec = min(metres, demand[lot])
                    key = (-rec, metres - rec, size, tuple(p.code for p in subset))
                    if best is None or key < best[0]:
                        best = (key, tuple(p.code for p in subset), rec, metres - rec)
            assert best is not None
            chosen += best[1]
            recovered += best[2]
            stranded += best[3]
        assert result.chosen == tuple(sorted(chosen))
        assert result.recovered_m == recovered
        assert result.stranded_m == stranded
        assert result.recovered_m >= result.greedy_recovered_m
