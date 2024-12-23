"""Risk report outcomes: every declared row runs, seeded rows answer."""

from __future__ import annotations

import pytest
from tests.conftest import Cli, inspect_roll_ok, produce, reserve

RISK_REPORT_NAMES = [
    "orders-shipping-30d",
    "orders-overdue-ship",
    "buyer-open-value-share",
    "style-open-quantity",
    "fabric-uninspected-ageing",
    "rolls-points-outliers",
    "reservations-stale-held",
    "cut-plans-low-efficiency",
    "bundles-stuck-stage",
    "production-defect-days",
    "inspections-pending-ageing",
    "rework-ageing-buckets",
    "cartons-unweighed",
    "shipments-late-booked",
    "invoices-overdue-buyers",
    "tna-blocked-owners",
    "findings-critical-open",
    "samples-rounds-high",
    "bookings-cutoff-week",
    "freight-quotes-expired-active",
    "penalty-accruals-open-value",
    "debit-notes-unpaid-age",
    "machines-maintenance-due",
    "subcontract-late-open",
]


@pytest.mark.parametrize("report_name", RISK_REPORT_NAMES)
def test_risk_report_runs_on_seeded_factory(factory: Cli, report_name: str) -> None:
    risk_report_result = factory.ok("report run", name=report_name, as_of="2026-03-25", limit=50)
    assert risk_report_result["report"] == report_name
    assert risk_report_result["as_of"] == "2026-03-25"
    assert isinstance(risk_report_result["rows"], list)
    assert risk_report_result["total"] == len(risk_report_result["rows"])


def test_orders_shipping_and_overdue_windows(factory: Cli) -> None:
    shipping = factory.ok("report run", name="orders-shipping-30d", as_of="2026-03-25")
    (orders_shipping_entry,) = shipping["rows"]
    assert orders_shipping_entry["po"] == "PO-1"
    assert orders_shipping_entry["days_to_ship"] == 7
    overdue = factory.ok("report run", name="orders-overdue-ship", as_of="2026-04-10")
    (late,) = overdue["rows"]
    assert late["days_late"] == 9
    assert late["value_cents"] == 625000


def test_buyer_share_and_style_quantity(factory: Cli) -> None:
    share = factory.ok("report run", name="buyer-open-value-share", as_of="2026-03-25")
    (buyer_row,) = share["rows"]
    assert buyer_row["buyer"] == "B-01"
    assert buyer_row["share_pct"] == 100.0
    style = factory.ok("report run", name="style-open-quantity", as_of="2026-03-25")
    (style_row,) = style["rows"]
    assert style_row["style"] == "ST-100"
    assert style_row["pieces"] == 1000
    assert style_row["next_ship"] == "2026-04-01"


def test_fabric_ageing_and_reservation_reports(factory: Cli) -> None:
    ageing = factory.ok("report run", name="fabric-uninspected-ageing", as_of="2026-03-25")
    (roll_row,) = ageing["rows"]
    assert roll_row["code"] == "R-1"
    assert roll_row["age_days"] == 74
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "1236")
    held = factory.ok("report run", name="reservations-stale-held", as_of="2026-03-25")
    (held_row,) = held["rows"]
    assert held_row["reservation"] == "RSV-1"
    assert held_row["po"] == "PO-1"


def test_production_defect_days_report(factory: Cli) -> None:
    produce(factory, 100, entry_date="2026-03-20", defects=8)
    produce(factory, 100, entry_date="2026-03-21", defects=1)
    production_defect_result = factory.ok(
        "report run", name="production-defect-days", as_of="2026-03-25"
    )
    (production_defect_entry,) = production_defect_result["rows"]
    assert production_defect_entry["entry_date"] == "2026-03-20"
    assert production_defect_entry["dhu"] == 8.0


def test_cartons_unweighed_and_invoices_overdue(factory: Cli) -> None:
    factory.create("carton", code="CTN-NOWEIGHT", quantity=50, gross_weight_kg="0")
    factory.create(
        "invoice",
        code="INV-OLD",
        amount_cents="1000.00",
        issued_date="2026-02-01",
        due_date="2026-03-01",
    )
    cartons_unweighed_cartons = factory.ok(
        "report run", name="cartons-unweighed", as_of="2026-03-25"
    )
    assert [
        cartons_unweighed_entry["carton"]
        for cartons_unweighed_entry in cartons_unweighed_cartons["rows"]
    ] == ["CTN-NOWEIGHT"]
    cartons_unweighed_invoices = factory.ok(
        "report run", name="invoices-overdue-buyers", as_of="2026-03-25"
    )
    (invoice_row,) = cartons_unweighed_invoices["rows"]
    assert invoice_row["buyer"] == "B-01"
    assert invoice_row["outstanding_cents"] == 100000
    assert invoice_row["oldest_due"] == "2026-03-01"
