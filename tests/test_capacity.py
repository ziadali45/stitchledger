"""Capacity loading, TNA slack and material requirement outcomes."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok, reserve, trim_stock


def test_capacity_by_week_seeded(factory: Cli) -> None:
    capacity_by_result = factory.ok("planning capacity", from_date="2026-03-30", weeks=2)
    assert capacity_by_result["active_lines"] == 1
    assert capacity_by_result["weekly_capacity_minutes"] == "48000.00"
    assert capacity_by_result["verdict"] == "within_capacity"
    first, second = capacity_by_result["rows"]
    assert first["week_start"] == "2026-03-30"
    assert first["orders"] == ["PO-1"]
    assert first["booked_minutes"] == "12500.00"
    assert first["load_pct"] == "26.04"
    assert second["booked_minutes"] == "0.00"
    assert second["verdict"] == "available"


def test_capacity_overloaded_week(factory: Cli) -> None:
    factory.create("purchase-order", code="PO-BIG", quantity=5000, ship_date="2026-04-02")
    capacity_overloaded_payload = factory.negative(
        "planning capacity", from_date="2026-03-30", weeks=1
    )
    assert capacity_overloaded_payload["verdict"] == "overloaded"
    assert capacity_overloaded_payload["overloaded_weeks"] == 1
    capacity_overloaded_row = capacity_overloaded_payload["rows"][0]
    assert capacity_overloaded_row["booked_minutes"] == "75000.00"
    assert capacity_overloaded_row["load_pct"] == "156.25"
    assert sorted(capacity_overloaded_row["orders"]) == ["PO-1", "PO-BIG"]


def test_capacity_overdue_order_lands_in_first_week(factory: Cli) -> None:
    capacity_overdue_result = factory.ok("planning capacity", from_date="2026-05-01", weeks=2)
    assert capacity_overdue_result["overdue_orders"] == ["PO-1"]
    assert capacity_overdue_result["rows"][0]["orders"] == ["PO-1"]


def test_tna_slack(factory: Cli) -> None:
    factory.refused("purchase-order tna-slack", key="PO-1", as_of="2025-11-01", error="no_tna")
    factory.ok("purchase-order tna-generate", key="PO-1")
    slack = factory.ok("purchase-order tna-slack", key="PO-1", as_of="2025-11-01")
    assert slack["tasks"] == 12
    assert slack["pending"] == 12
    assert slack["overdue"] == []
    assert slack["verdict"] == "on_track"
    assert slack["business_days_to_ship"] > 40
    tna_slack_payload = factory.negative("purchase-order tna-slack", key="PO-1", as_of="2026-04-10")
    assert tna_slack_payload["verdict"] == "late"
    assert tna_slack_payload["business_days_to_ship"] < 0
    assert "shipment" in tna_slack_payload["overdue"]


def test_material_requirements_short_then_covered(factory: Cli) -> None:
    material_requirements_payload = factory.negative(
        "purchase-order material-requirements", key="PO-1"
    )
    assert material_requirements_payload["verdict"] == "short"
    assert material_requirements_payload["shortages"] == 2
    rows = {row["item_code"]: row for row in material_requirements_payload["rows"]}
    assert rows["FAB-1"]["required"] == "1236.0000"
    assert rows["FAB-1"]["shortage"] == "1236.0000"
    assert rows["LBL-1"]["required"] == "1000.0000"
    assert material_requirements_payload["total_material_cost_cents"] == 257200
    assert material_requirements_payload["material_cost_per_garment_cents"] == "257.20"
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "1236")
    trim_stock(factory, 1000)
    covered = factory.ok("purchase-order material-requirements", key="PO-1")
    assert covered["verdict"] == "covered"
    assert covered["shortages"] == 0
    rows = {row["item_code"]: row for row in covered["rows"]}
    assert rows["FAB-1"]["committed"] == "1236.0000"
    assert rows["LBL-1"]["available_stock"] == "1000.0000"


def test_material_requirements_committed_is_per_fabric(factory: Cli) -> None:

    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "1236")
    factory.create(
        "bom-line",
        item_kind="fabric",
        item_code="FAB-2",
        description="Lining",
        consumption="0.50",
        unit="metre",
        wastage_bp=0,
        unit_cost_cents="1.00",
    )
    material_requirements_result = factory.refused(
        "purchase-order material-requirements", key="PO-1"
    )
    assert material_requirements_result["verdict"] == "short"
    by_code = {row["item_code"]: row for row in material_requirements_result["rows"]}
    assert by_code["FAB-1"]["committed"] == "1236.0000"
    assert by_code["FAB-1"]["shortage"] == "0.0000"
    # The FAB-1 reservation must not cover the lining fabric.
    assert by_code["FAB-2"]["required"] == "500.0000"
    assert by_code["FAB-2"]["committed"] == "0.0000"
    assert by_code["FAB-2"]["shortage"] == "500.0000"
    assert by_code["FAB-2"]["verdict"] == "short"
