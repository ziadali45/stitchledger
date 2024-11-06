"""Risk and operations board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok, produce, reserve


def _inspection(factory: Cli, code: str, inspected: str) -> None:
    factory.create("inspection", code=code, po_id="PO-1", kind="final", lot_size=1000, aql="2.5")
    factory.ok(
        "inspection result", key=code, defects_found=0, inspector="Nadia", inspected_date=inspected
    )


def _defects(factory: Cli, inspection_code: str, code: str, count: int) -> None:
    factory.create(
        "defect-record",
        inspection_id=inspection_code,
        defect_code=code,
        category="stitching",
        severity="major",
        count=count,
    )


def test_order_risk_scoreboard_critical_when_unproduced_near_ship(factory: Cli) -> None:
    # PO-1 ships 2026-04-01; at 2026-03-25 nothing is produced or
    # packed: 30.67 time + 30 unproduced + 20 unpacked = 80.67.
    payload = factory.negative("planning order-risk", as_of="2026-03-25")
    assert payload["verdict"] == "critical_present"
    assert payload["critical"] == 1
    (entry,) = payload["rows"]
    assert entry["po"] == "PO-1"
    assert entry["days_to_ship"] == 7
    assert entry["risk_score"] == "80.67"
    assert entry["band"] == "critical"


def test_order_risk_scoreboard_steady_when_produced_and_packed(factory: Cli) -> None:
    produce(factory, 1000)
    factory.create("carton", code="CTN-1", quantity=1000, gross_weight_kg="210")
    result = factory.ok("planning order-risk", as_of="2026-02-01")
    assert result["verdict"] == "steady_book"
    (entry,) = result["rows"]
    assert entry["produced"] == 1000
    assert entry["packed"] == 1000
    assert entry["band"] == "steady"


def test_fabric_cover_horizon_thin_then_covered(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "1236")
    payload = factory.negative("fabric cover-horizon", as_of="2026-03-25")
    assert payload["verdict"] == "cover_thin"
    (entry,) = payload["rows"]
    assert entry["fabric_code"] == "FAB-1"
    assert entry["inspected_m"] == "1500.000"
    assert entry["held_m"] == "1236.000"
    assert entry["free_m"] == "264.000"
    assert entry["state"] == "thin"


def test_fabric_cover_horizon_uninspected_is_not_cover(factory: Cli) -> None:
    result = factory.ok("fabric cover-horizon", as_of="2026-03-25")
    (entry,) = result["rows"]
    assert entry["inspected_m"] == "0.000"
    assert entry["uninspected_m"] == "1500.000"
    assert entry["cover_ratio"] is None
    assert result["verdict"] == "cover_ok"


def test_line_efficiency_trend_falling_line(factory: Cli) -> None:
    produce(factory, 100, entry_date="2026-03-16")
    produce(factory, 45, entry_date="2026-03-23", defects=2)
    produce(factory, 35, entry_date="2026-03-25", defects=1)
    payload = factory.negative("sewing-line efficiency-trend", as_of="2026-03-28", window_days=7)
    assert payload["verdict"] == "line_falling"
    (entry,) = payload["rows"]
    assert entry["line"] == "L-1"
    assert entry["recent_produced"] == 80
    assert entry["prior_produced"] == 100
    assert entry["state"] == "falling"


def test_line_efficiency_trend_refuses_tiny_window(factory: Cli) -> None:
    refused = factory.refused(
        "sewing-line efficiency-trend", as_of="2026-03-28", window_days=2, expect=2
    )
    assert refused["error"] == "out_of_range"


def test_defect_cusum_board_drifting_code(factory: Cli) -> None:
    for code, inspected, count in (
        ("INS-JAN", "2026-01-15", 10),
        ("INS-FEB", "2026-02-15", 10),
        ("INS-MAR", "2026-03-15", 50),
        ("INS-APR", "2026-04-15", 60),
    ):
        _inspection(factory, code, inspected)
        _defects(factory, code, "OPEN-SEAM", count)
    payload = factory.negative("quality defect-cusum", as_of="2026-04-30", months=6)
    assert payload["verdict"] == "defect_drift"
    (entry,) = payload["rows"]
    assert entry["defect_code"] == "OPEN-SEAM"
    assert entry["baseline_monthly_mean"] == "10.00"
    assert entry["cusum_end"] == "90.00"
    assert entry["state"] == "drifting"


def test_defect_cusum_board_stable_code(factory: Cli) -> None:
    for code, inspected, count in (
        ("INS-JAN", "2026-01-15", 10),
        ("INS-FEB", "2026-02-15", 12),
        ("INS-MAR", "2026-03-15", 11),
        ("INS-APR", "2026-04-15", 13),
    ):
        _inspection(factory, code, inspected)
        _defects(factory, code, "SHADE-BAND", count)
    result = factory.ok("quality defect-cusum", as_of="2026-04-30", months=6)
    assert result["verdict"] == "defects_stable"
    (entry,) = result["rows"]
    assert entry["state"] == "stable"
