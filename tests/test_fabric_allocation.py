"""Fabric allocation planning mode on the shade-plan leaf.

Allocation mode simulates a greedy best-fit roll allocation for a
stated demand: per-roll taken/remaining metres, unmet demand,
projected remnants and waste, and why each roll was chosen or
skipped. It writes nothing; reserving stays with reservation create.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal

from tests.conftest import Cli, inspect_roll_ok, reserve


def add_roll(factory: Cli, code: str, lot: str, metres: str, *, inspect: bool = True) -> None:
    factory.fabric_roll(code, shade_lot=lot, length_m=metres)
    if inspect:
        inspect_roll_ok(factory, code=code, metres=metres)


def allocate(factory: Cli, required_m: str, **fields: object) -> dict:
    return factory.ok(
        "fabric shade-plan",
        fabric_code="FAB-1",
        colour="navy",
        required_m=required_m,
        mode="allocation",
        **fields,
    )


def roll_rows(payload: dict) -> dict[str, dict]:
    return {row["roll"]: row for row in payload["rolls"]}


def write_snapshot(factory: Cli) -> tuple[int, int, tuple[tuple[str, str], ...]]:
    with sqlite3.connect(factory.db_path) as conn:
        reservations = conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
        audit_rows = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        statuses = tuple(
            conn.execute("SELECT code, status FROM fabric_rolls ORDER BY code").fetchall()
        )
    return reservations, audit_rows, statuses


def test_allocation_prefers_exact_fit_over_wasteful_roll(
    factory: Cli, roll_inspected: Cli
) -> None:
    add_roll(factory, "R-2", "S1", "400")
    add_roll(factory, "R-3", "S1", "450")
    before = write_snapshot(factory)

    plan = allocate(factory, "400")

    assert plan["verdict"] == "covered"
    assert plan["mode"] == "allocation"
    assert plan["simulation_only"] is True
    assert plan["method"] == "greedy_best_fit_decreasing"
    assert [
        (row["roll"], row["taken_m"], row["remaining_m"], row["reason"]) for row in plan["plan"]
    ] == [("R-2", "400", "0", "exact_fit")]
    assert plan["allocated_m"] == "400"
    assert plan["unmet_m"] == "0"
    assert plan["rolls_opened"] == 1
    assert plan["exact_fit_rolls"] == 1
    assert plan["projected_remnant_count"] == 0
    assert plan["projected_remnant_m"] == "0"
    assert plan["waste_m"] == "0"
    rows = roll_rows(plan)
    assert rows["R-2"]["decision"] == "chosen"
    # The 1500 m and 450 m rolls stay whole: a tighter fit existed.
    assert rows["R-1"]["decision"] == "skipped"
    assert rows["R-1"]["reason"] == "not_needed_better_fit"
    assert rows["R-1"]["taken_m"] == "0"
    assert rows["R-1"]["remaining_m"] == "1500"
    assert rows["R-3"]["reason"] == "not_needed_better_fit"
    # Simulation only: no reservations, no audit rows, no status moves.
    assert write_snapshot(factory) == before


def test_allocation_honours_shade_lot_constraint(factory: Cli, roll_inspected: Cli) -> None:
    add_roll(factory, "R-2", "S2", "400")
    add_roll(factory, "R-3", "S2", "400")

    # Unpinned, the plan still stays inside one lot: S2 covers 700
    # stranding 100, where S1 would strand 800.
    plan = allocate(factory, "700")
    assert plan["shade_lots"] == ["S2"]
    assert plan["mixed_shade"] is False
    assert [(row["roll"], row["taken_m"], row["remaining_m"]) for row in plan["plan"]] == [
        ("R-2", "400", "0"),
        ("R-3", "300", "100"),
    ]
    assert plan["projected_remnant_count"] == 1
    assert plan["waste_m"] == "100"
    assert roll_rows(plan)["R-1"]["reason"] == "shade_mismatch"

    # A stated shade lot pins the plan to that lot outright.
    pinned = allocate(factory, "700", shade_lot="S1")
    assert pinned["shade_lot"] == "S1"
    assert pinned["shade_lots"] == ["S1"]
    assert [(row["roll"], row["taken_m"], row["remaining_m"]) for row in pinned["plan"]] == [
        ("R-1", "700", "800")
    ]
    assert pinned["waste_m"] == "800"
    rows = roll_rows(pinned)
    assert rows["R-2"]["reason"] == "shade_mismatch"
    assert rows["R-3"]["reason"] == "shade_mismatch"

    # Mixing lots happens only when explicitly allowed.
    mixed = allocate(factory, "1600", allow_mixed_shade=True)
    assert mixed["mixed_shade"] is True
    assert mixed["shade_lots"] == ["S1", "S2"]
    assert sum(Decimal(row["taken_m"]) for row in mixed["plan"]) == Decimal("1600")
    assert mixed["unmet_m"] == "0"


def test_allocation_respects_reservations_and_inspection(
    factory: Cli, roll_inspected: Cli
) -> None:
    reserve(factory, "RSV-1", "1500")  # R-1 fully held
    add_roll(factory, "R-2", "S1", "300")
    add_roll(factory, "R-3", "S1", "500", inspect=False)  # still received
    add_roll(factory, "R-4", "S1", "200")
    factory.reservation("RSV-2", roll_id="R-4", metres="200")
    factory.ok("reservation issue", key="RSV-2")  # R-4 issued out
    add_roll(factory, "R-5", "S1", "500")
    factory.reservation("RSV-3", roll_id="R-5", metres="200")  # 300 free

    plan = allocate(factory, "250")
    rows = roll_rows(plan)
    assert rows["R-1"]["reason"] == "reserved"
    assert rows["R-1"]["held_m"] == "1500"
    assert rows["R-1"]["free_m"] == "0"
    assert rows["R-3"]["reason"] == "not_inspected"
    assert rows["R-4"]["reason"] == "insufficient_free_m"
    assert rows["R-4"]["issued_m"] == "200"
    # Only free metres count: R-5 offers 300, not its 500 inspected.
    assert rows["R-5"]["free_m"] == "300"
    assert rows["R-5"]["held_m"] == "200"
    assert plan["total_free_m"] == "600"
    assert [(row["roll"], row["taken_m"], row["remaining_m"]) for row in plan["plan"]] == [
        ("R-2", "250", "50")
    ]

    # A demand past one roll takes whole rolls first, then best fit.
    bigger = allocate(factory, "550")
    assert [(row["roll"], row["taken_m"], row["reason"]) for row in bigger["plan"]] == [
        ("R-2", "300", "largest_available_partial"),
        ("R-5", "250", "best_fit"),
    ]
    assert bigger["allocated_m"] == "550"
    assert bigger["waste_m"] == "50"
    assert bigger["projected_remnant_count"] == 1


def test_allocation_states_unmet_demand_and_exits_one(
    factory: Cli, roll_inspected: Cli
) -> None:
    add_roll(factory, "R-2", "S2", "400")
    before = write_snapshot(factory)

    plan = factory.negative(
        "fabric shade-plan",
        fabric_code="FAB-1",
        colour="navy",
        required_m="2000",
        mode="allocation",
    )
    assert plan["verdict"] == "short"
    # No silent mixing to close the gap: S1 alone is proposed and
    # the exact unmet metres are stated.
    assert plan["allocated_m"] == "1500"
    assert plan["unmet_m"] == "500"
    assert plan["shortfall_m"] == "500"
    assert roll_rows(plan)["R-2"]["reason"] == "shade_mismatch"
    assert write_snapshot(factory) == before

    mixed = factory.negative(
        "fabric shade-plan",
        fabric_code="FAB-1",
        colour="navy",
        required_m="2000",
        mode="allocation",
        allow_mixed_shade=True,
    )
    assert mixed["allocated_m"] == "1900"
    assert mixed["unmet_m"] == "100"


def test_allocation_refuses_bad_demand(factory: Cli, roll_inspected: Cli) -> None:
    base = {"fabric_code": "FAB-1", "colour": "navy", "mode": "allocation"}
    factory.refused(
        "fabric shade-plan", **base, required_m="0", expect=2, error="out_of_range"
    )
    factory.refused(
        "fabric shade-plan", **base, required_m="abc", expect=2, error="bad_decimal"
    )
    factory.refused(
        "fabric shade-plan",
        **base,
        required_m="100",
        shade_lot="S1",
        allow_mixed_shade=True,
        error="bad_requirement",
    )
    factory.refused(
        "fabric shade-plan",
        fabric_code="FAB-1",
        colour="",
        required_m="100",
        mode="allocation",
        error="bad_requirement",
    )
    # An unknown mode is a usage error, never a silent shade plan.
    factory.unusable(
        "fabric shade-plan",
        fabric_code="FAB-1",
        colour="navy",
        required_m="100",
        mode="optimal",
    )
