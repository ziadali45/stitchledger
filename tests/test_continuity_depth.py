"""Reservation-continuity disruption scenarios: lose a roll, a
supplier, or settling time, and state the cheapest recovery.

Seeded cover: PO-1 holds 90.25m on R-A (Alpha, received 2026-03-28)
and 5m on R-B (Beta, 100m inspected, 95m free), all FAB-1 navy S1,
plus a 90.25m available remnant REM-1 cut from R-B. Losing R-A
therefore shorts PO-1 exactly 90.25m, which the remnant covers with
no leftover while the substitute roll R-B would strand 4.75m.
"""

from __future__ import annotations

import sqlite3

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
        ({"lose_roll": "R-A"}, [{"roll": "R-A", "reasons": ["lost_roll"]}]),
        ({"lose_supplier": "Alpha"}, [{"roll": "R-A", "reasons": ["lost_supplier"]}]),
        # R-A arrived 2026-03-28: three days old at as_of, inside a
        # seven-day settling delay; R-B and seeded R-1 are older.
        (
            {"delay_days": 7, "as_of": "2026-03-31"},
            [{"roll": "R-A", "reasons": ["delayed"]}],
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
    assert group["recovery_pieces"] == [{"kind": "remnant", "code": "REM-1", "metres": "90.25"}]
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
    assert group["recovery_method"] == "all_available"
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
    assert scenario["disrupted_rolls"] == [{"roll": "R-G", "reasons": ["lost_supplier"]}]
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
