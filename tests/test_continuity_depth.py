"""Reservation-continuity disruption scenarios: lose a roll, a
supplier, or settling time, and state the cheapest recovery.
Reallocation across orders is joint under ship-date priority, and a
sweep replays every held supplier failing alone.

Seeded cover: PO-1 holds 90.25m on R-A (Alpha, received 2026-03-28)
and 5m on R-B (Beta, 100m inspected, 95m free), all FAB-1 navy S1,
plus a 90.25m available remnant REM-1 cut from R-B. Losing R-A
therefore shorts PO-1 exactly 90.25m, which the remnant covers with
no leftover while the substitute roll R-B would strand 4.75m.
"""

from __future__ import annotations

import itertools
import sqlite3
from decimal import Decimal

import pytest

from tests.conftest import Cli, fabric_roll, inspect_roll_ok, second_order

BOARD = "fabric reservation-continuity"


def seeded_cover(factory: Cli) -> None:
    fabric_roll(factory, "R-A", supplier="Alpha", length_m="200", received_date="2026-03-28")
    inspect_roll_ok(factory, "R-A", "200")
    fabric_roll(factory, "R-B", supplier="Beta", length_m="100", received_date="2026-01-10")
    inspect_roll_ok(factory, "R-B", "100")
    factory.reservation("RES-1", roll_id="R-A", metres="90.25")
    factory.reservation("RES-2", roll_id="R-B", metres="5")
    factory.remnant("REM-1", roll_id="R-B", metres="90.25")


def table_counts(factory: Cli) -> dict[str, int]:
    queries = {
        "audit_log": "SELECT COUNT(*) FROM audit_log",
        "reservations": "SELECT COUNT(*) FROM reservations",
        "fabric_rolls": "SELECT COUNT(*) FROM fabric_rolls",
        "remnants": "SELECT COUNT(*) FROM remnants",
    }
    with sqlite3.connect(factory.db_path) as conn:
        return {table: conn.execute(sql).fetchone()[0] for table, sql in queries.items()}


def test_baseline_unchanged_without_disruption(factory: Cli) -> None:
    seeded_cover(factory)
    baseline = factory.ok(BOARD)
    assert baseline["verdict"] == "single_lot_dominant"
    assert "scenario" not in baseline
    # Explicit no-disruption arguments are the same answer, exactly.
    explicit = factory.ok(BOARD, lose_roll="", lose_supplier="", delay_days=0, as_of="2026-03-31")
    assert explicit == baseline


@pytest.mark.parametrize(
    ("disruption", "disrupted"),
    [
        (
            {"lose_roll": "R-A"},
            [
                {
                    "roll": "R-A",
                    "reasons": ["lost_roll"],
                    "supplier": "Alpha",
                    "held_m": "90.25",
                    "free_m": "109.75",
                }
            ],
        ),
        (
            {"lose_supplier": "Alpha"},
            [
                {
                    "roll": "R-A",
                    "reasons": ["lost_supplier"],
                    "supplier": "Alpha",
                    "held_m": "90.25",
                    "free_m": "109.75",
                }
            ],
        ),
        # R-A arrived 2026-03-28: three days old at as_of, inside a
        # seven-day settling delay; R-B and seeded R-1 are older.
        (
            {"delay_days": 7, "as_of": "2026-03-31"},
            [
                {
                    "roll": "R-A",
                    "reasons": ["delayed"],
                    "supplier": "Alpha",
                    "held_m": "90.25",
                    "free_m": "109.75",
                }
            ],
        ),
    ],
)
def test_disruption_uncovers_order_and_remnant_recovers(
    factory: Cli, disruption: dict[str, object], disrupted: list[dict[str, object]]
) -> None:
    seeded_cover(factory)
    before = table_counts(factory)
    payload = factory.ok(BOARD, **disruption)
    # Recovered cover keeps the baseline verdict and exit code.
    assert payload["verdict"] == "single_lot_dominant"
    scenario = payload["scenario"]
    assert scenario["baseline_verdict"] == "single_lot_dominant"
    assert scenario["scenario_verdict"] == "cover_recovered"
    assert scenario["verdict_changed"] is False
    assert scenario["disrupted_rolls"] == disrupted
    assert scenario["orders_checked"] == 1
    assert scenario["orders_losing_cover"] == 1
    assert scenario["fully_recovered_orders"] == 1
    assert scenario["lost_m"] == "90.25"
    assert scenario["recovered_m"] == "90.25"
    assert scenario["residual_short_m"] == "0"
    (row,) = scenario["rows"]
    assert row["po"] == "PO-1"
    assert row["baseline_held_m"] == "95.25"
    assert row["lost_m"] == "90.25"
    assert row["residual_short_m"] == "0"
    (group,) = row["groups"]
    assert (group["fabric_code"], group["colour"], group["shade_lot"]) == ("FAB-1", "navy", "S1")
    assert group["short_m"] == "90.25"
    assert group["recovery_method"] == "exact_subset"
    # The remnant fits exactly; substitute roll R-B (95m free) would
    # strand 4.75m, so least leftover picks the remnant.
    assert group["recovery_pieces"] == [
        {
            "kind": "remnant",
            "code": "REM-1",
            "metres": "90.25",
            "applied_m": "90.25",
            "stranded_m": "0",
        }
    ]
    assert group["selected_m"] == "90.25"
    assert (row["priority"], row["surviving_m"], row["cover_after_m"]) == (1, "5", "95.25")
    assert row["cover_after_pct"] == "100.00" and row["fully_recovered"] is True
    assert scenario["selected_m"] == "90.25" and scenario["leftover_m"] == "0"
    assert scenario["earliest_residual_ship_date"] is None
    assert group["leftover_m"] == "0"
    # Simulation only: no writes, no audit rows, baseline intact.
    assert table_counts(factory) == before
    assert factory.ok(BOARD)["rows"] == payload["rows"]


def test_unrecovered_shortfall_answers_cover_lost(factory: Cli) -> None:
    fabric_roll(factory, "R-A", supplier="Alpha", length_m="200")
    inspect_roll_ok(factory, "R-A", "200")
    fabric_roll(factory, "R-B", supplier="Beta", length_m="40")
    inspect_roll_ok(factory, "R-B", "40")
    second_order(factory)
    factory.reservation("RES-1", roll_id="R-A", metres="90")
    factory.reservation("RES-2", po_id="PO-2", roll_id="R-A", metres="50")
    factory.reservation("RES-3", roll_id="R-B", metres="10")
    factory.remnant("REM-1", roll_id="R-B", metres="40")
    payload = factory.negative(BOARD, lose_roll="R-A")
    assert payload["verdict"] == "cover_lost"
    scenario = payload["scenario"]
    assert scenario["scenario_verdict"] == "cover_lost"
    assert scenario["verdict_changed"] is True
    assert scenario["orders_checked"] == 2
    assert scenario["orders_losing_cover"] == 2
    assert scenario["fully_recovered_orders"] == 0
    assert scenario["lost_m"] == "140"
    assert scenario["recovered_m"] == "70"
    assert scenario["residual_short_m"] == "70"
    first, second = scenario["rows"]
    # PO-1 ships first, so it takes every surviving piece (remnant
    # 40m + R-B's 30m free) and is still 20m short; PO-2 then finds
    # the pool empty -- no piece is promised twice.
    assert (first["po"], first["lost_m"], first["residual_short_m"]) == ("PO-1", "90", "20")
    (group,) = first["groups"]
    # Two orders short in one group: joint allocation, and priority
    # means PO-1 keeps every piece rather than sharing the shortfall.
    assert group["recovery_method"] == "joint_exact_subset"
    assert group["selected_m"] == "70"
    assert {
        (piece["code"], piece["applied_m"], piece["stranded_m"])
        for piece in group["recovery_pieces"]
    } == {("REM-1", "40", "0"), ("R-B", "30", "0")}
    assert (
        first["priority"],
        first["surviving_m"],
        first["cover_after_m"],
        first["cover_after_pct"],
    ) == (1, "10", "80", "80.00")
    assert (second["priority"], second["cover_after_pct"]) == (2, "0.00")
    assert scenario["partially_recovered_orders"] == 1
    assert scenario["unrecovered_orders"] == 1
    assert scenario["selected_m"] == "70" and scenario["leftover_m"] == "0"
    assert scenario["earliest_residual_ship_date"] == "2026-04-01"
    assert {(piece["kind"], piece["code"]) for piece in group["recovery_pieces"]} == {
        ("remnant", "REM-1"),
        ("substitute_roll", "R-B"),
    }
    assert (second["po"], second["lost_m"], second["recovered_m"]) == ("PO-2", "50", "0")
    assert second["residual_short_m"] == "50"


def test_disruption_without_held_cover_is_intact(factory: Cli) -> None:
    seeded_cover(factory)
    fabric_roll(factory, "R-G", supplier="Gamma", length_m="50")
    inspect_roll_ok(factory, "R-G", "50")
    payload = factory.ok(BOARD, lose_supplier="Gamma")
    scenario = payload["scenario"]
    assert scenario["scenario_verdict"] == "cover_intact"
    assert scenario["disrupted_rolls"] == [
        {
            "roll": "R-G",
            "reasons": ["lost_supplier"],
            "supplier": "Gamma",
            "held_m": "0",
            "free_m": "50",
        }
    ]
    assert scenario["disrupted_free_m"] == "50"
    # Gamma holds no cover, so it is no sweep entry; Alpha and Beta
    # both recover alone, ranked by lost metres at equal residual.
    assert [entry["supplier"] for entry in scenario["supplier_failures"]] == ["Alpha", "Beta"]
    assert scenario["worst_supplier"] == "Alpha"
    assert scenario["orders_losing_cover"] == 0
    assert scenario["lost_m"] == "0"
    assert scenario["rows"] == []


@pytest.mark.parametrize(
    ("disruption", "error"),
    [
        ({"lose_roll": "R-NOPE"}, "unknown_roll"),
        ({"lose_supplier": "Nobody"}, "unknown_supplier"),
        ({"lose_roll": "bad code!"}, "bad_code"),
        ({"delay_days": -1}, "out_of_range"),
        ({"delay_days": 366}, "out_of_range"),
    ],
)
def test_disruption_refusals(factory: Cli, disruption: dict[str, object], error: str) -> None:
    seeded_cover(factory)
    payload = factory.unusable(BOARD, **disruption)
    assert isinstance(payload, dict)
    assert payload["error"] == error


def test_joint_reallocation_beats_sequential_stranding(factory: Cli) -> None:
    # PO-1 (ships first) is short 13m, PO-2 short 12m, same group.
    # Sequential least-leftover gives PO-1 R-A+R-B (8+5 exact), leaving
    # 7+6+4 for PO-2, whose best cover strands 1m. Joint allocation
    # keeps both orders' recovered metres and strands nothing:
    # PO-1 takes 7+6, PO-2 takes 8+4.
    fabric_roll(factory, "R-L", supplier="Alpha", length_m="100")
    inspect_roll_ok(factory, "R-L", "100")
    pieces = {"R-A": "8", "R-B": "5", "R-C": "7", "R-D": "6", "R-E": "4"}
    for code, metres in pieces.items():
        fabric_roll(factory, code, supplier="Beta", length_m=metres)
        inspect_roll_ok(factory, code, metres)
    second_order(factory)
    factory.reservation("RES-1", roll_id="R-L", metres="13")
    factory.reservation("RES-2", po_id="PO-2", roll_id="R-L", metres="12")
    payload = factory.ok(BOARD, lose_roll="R-L")
    scenario = payload["scenario"]
    assert scenario["scenario_verdict"] == "cover_recovered"
    assert (scenario["lost_m"], scenario["recovered_m"], scenario["leftover_m"]) == (
        "25",
        "25",
        "0",
    )
    first, second = scenario["rows"]
    assert (first["po"], first["priority"], first["cover_after_pct"]) == ("PO-1", 1, "100.00")
    assert (second["po"], second["priority"], second["cover_after_pct"]) == ("PO-2", 2, "100.00")
    assigned = []
    for row in (first, second):
        (group,) = row["groups"]
        assert group["recovery_method"] == "joint_exact_subset"
        assigned.append({piece["code"] for piece in group["recovery_pieces"]})
    assert assigned == [{"R-C", "R-D"}, {"R-A", "R-E"}]
    # Oracle: every assignment of the five pieces to PO-1, PO-2 or
    # unused, keyed by priority-recovered, stranded, count, codes.
    needs = [Decimal(13), Decimal(12)]
    codes = sorted(pieces)
    best_key, best_assignment = None, None
    for owners in itertools.product(range(3), repeat=len(codes)):
        groups = [
            [codes[i] for i, owner in enumerate(owners) if owner == side] for side in range(2)
        ]
        recovered, leftover = [], Decimal(0)
        for need, group in zip(needs, groups, strict=True):
            selected = sum((Decimal(pieces[code]) for code in group), Decimal(0))
            recovered.append(-min(selected, need))
            leftover += max(Decimal(0), selected - need)
        key = (
            tuple(recovered),
            leftover,
            sum(len(g) for g in groups),
            tuple(tuple(sorted(f"substitute_roll:{code}" for code in g)) for g in groups),
        )
        if best_key is None or key < best_key:
            best_key, best_assignment = key, [set(g) for g in groups]
    assert assigned == best_assignment
    assert best_key is not None and best_key[1] == 0


def test_supplier_failure_sweep_exact_quantities(factory: Cli) -> None:
    # Held cover: Alpha 60 (PO-1), Beta 40 (PO-1, 10m free, 25m
    # remnant cut from its roll), Gamma 30 (PO-2); Delta holds none
    # but has 20m free. Losing Beta also loses its remnant, which is
    # why Beta -- not the larger Alpha -- is the worst failure.
    for code, supplier, length in [
        ("R-A", "Alpha", "60"),
        ("R-B", "Beta", "50"),
        ("R-C", "Gamma", "30"),
        ("R-D", "Delta", "20"),
    ]:
        fabric_roll(factory, code, supplier=supplier, length_m=length)
        inspect_roll_ok(factory, code, length)
    second_order(factory)
    factory.reservation("RES-1", roll_id="R-A", metres="60")
    factory.reservation("RES-2", roll_id="R-B", metres="40")
    factory.reservation("RES-3", po_id="PO-2", roll_id="R-C", metres="30")
    factory.remnant("REM-1", roll_id="R-B", metres="25")
    before = table_counts(factory)
    payload = factory.negative(BOARD, lose_supplier="Alpha")
    scenario = payload["scenario"]
    assert (
        scenario["lost_m"],
        scenario["selected_m"],
        scenario["recovered_m"],
        scenario["residual_short_m"],
        scenario["leftover_m"],
    ) == ("60", "55", "55", "5", "0")
    assert scenario["partially_recovered_orders"] == 1
    assert scenario["earliest_residual_ship_date"] == "2026-04-01"
    (row,) = scenario["rows"]
    assert (row["surviving_m"], row["cover_after_m"], row["cover_after_pct"]) == (
        "40",
        "95",
        "95.00",
    )
    assert scenario["supplier_failures"] == [
        {
            "supplier": "Beta",
            "held_m": "40",
            "held_share_pct": "30.77",
            "rolls_disrupted": 1,
            "orders_losing_cover": 1,
            "fully_recovered_orders": 0,
            "lost_m": "40",
            "recovered_m": "20",
            "residual_short_m": "20",
            "scenario_verdict": "cover_lost",
        },
        {
            "supplier": "Alpha",
            "held_m": "60",
            "held_share_pct": "46.15",
            "rolls_disrupted": 1,
            "orders_losing_cover": 1,
            "fully_recovered_orders": 0,
            "lost_m": "60",
            "recovered_m": "55",
            "residual_short_m": "5",
            "scenario_verdict": "cover_lost",
        },
        {
            "supplier": "Gamma",
            "held_m": "30",
            "held_share_pct": "23.08",
            "rolls_disrupted": 1,
            "orders_losing_cover": 1,
            "fully_recovered_orders": 1,
            "lost_m": "30",
            "recovered_m": "30",
            "residual_short_m": "0",
            "scenario_verdict": "cover_recovered",
        },
    ]
    assert scenario["worst_supplier"] == "Beta"
    assert table_counts(factory) == before


def test_recovery_never_mixes_shade_lots(factory: Cli) -> None:
    # Short 50m in S1 and 30m in S2; S2 has 100m free, S1 only 20m.
    # The S2 surplus must not cover the S1 residual.
    fabric_roll(factory, "R-A", supplier="Alpha", length_m="50", shade_lot="S1")
    inspect_roll_ok(factory, "R-A", "50")
    fabric_roll(factory, "R-B", supplier="Alpha", length_m="30", shade_lot="S2")
    inspect_roll_ok(factory, "R-B", "30")
    fabric_roll(factory, "R-C", supplier="Beta", length_m="20", shade_lot="S1")
    inspect_roll_ok(factory, "R-C", "20")
    fabric_roll(factory, "R-D", supplier="Beta", length_m="100", shade_lot="S2")
    inspect_roll_ok(factory, "R-D", "100")
    factory.reservation("RES-1", roll_id="R-A", metres="50")
    factory.reservation("RES-2", roll_id="R-B", metres="30")
    payload = factory.negative(BOARD, lose_supplier="Alpha")
    scenario = payload["scenario"]
    assert (
        scenario["lost_m"],
        scenario["selected_m"],
        scenario["recovered_m"],
        scenario["leftover_m"],
        scenario["residual_short_m"],
    ) == ("80", "120", "50", "70", "30")
    (row,) = scenario["rows"]
    s1, s2 = row["groups"]
    assert (s1["shade_lot"], s1["recovered_m"], s1["residual_short_m"]) == ("S1", "20", "30")
    assert (s2["shade_lot"], s2["selected_m"], s2["leftover_m"]) == ("S2", "100", "70")
    assert s2["recovery_pieces"] == [
        {
            "kind": "substitute_roll",
            "code": "R-D",
            "metres": "100",
            "applied_m": "30",
            "stranded_m": "70",
        }
    ]


def test_combined_reasons_counted_once_and_delay_boundary(factory: Cli) -> None:
    seeded_cover(factory)
    # R-A received 2026-03-28 is exactly three days old at as_of:
    # received fewer than delay_days before as_of is the disruption,
    # so the boundary itself is intact.
    boundary = factory.ok(BOARD, delay_days=3, as_of="2026-03-31")["scenario"]
    assert boundary["scenario_verdict"] == "cover_intact"
    assert boundary["disrupted_rolls"] == [] and boundary["lost_m"] == "0"
    # One roll hit by all three reasons is lost once, not three times.
    combined = factory.ok(
        BOARD, lose_roll="R-A", lose_supplier="Alpha", delay_days=7, as_of="2026-03-31"
    )["scenario"]
    assert combined["disrupted_rolls"] == [
        {
            "roll": "R-A",
            "reasons": ["lost_roll", "lost_supplier", "delayed"],
            "supplier": "Alpha",
            "held_m": "90.25",
            "free_m": "109.75",
        }
    ]
    assert (combined["lost_m"], combined["recovered_m"], combined["residual_short_m"]) == (
        "90.25",
        "90.25",
        "0",
    )
