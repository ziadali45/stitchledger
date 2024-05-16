"""Fourth insight-report batch: exact rows over seeded data."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, finish, inspect_roll_ok, make_invoice, pack, ship
from tests.test_compliance import finding_with_capa

NEW_REPORTS = [
    "supplier-rejection",
    "inventory-by-status",
    "remnant-stock-by-colour",
    "lc-by-status",
    "capa-by-status",
    "finishing-by-process-status",
    "shipment-paper",
]


def report(factory: Cli, name: str) -> dict:
    return factory.ok("report run", name=name, as_of="2026-03-20")


def seed(factory: Cli) -> None:
    inspect_roll_ok(factory)
    factory.ok(
        "remnant create", code="REM-1", roll_id="R-1", metres="50", colour="navy", shade_lot="S1"
    )
    factory.ok(
        "lc-milestone create",
        code="LC-1",
        po_id="PO-1",
        name="sight",
        pct_bp=3000,
        due_date="2026-03-01",
    )
    finding_with_capa(factory)
    finish(factory, "FIN-1", "wash", 1000)
    pack(factory)
    accept_final(factory)
    ship(factory)
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    make_invoice(factory)


def test_new_reports_listed(factory: Cli) -> None:
    listing = factory.ok("report list")
    assert listing["total"] == 59
    names = {row["name"] for row in listing["rows"]}
    assert set(NEW_REPORTS) <= names


def test_supplier_and_inventory_reports(factory: Cli) -> None:
    seed(factory)
    supplier = report(factory, "supplier-rejection")["rows"]
    assert supplier == [
        {"supplier": "", "rolls": 1, "passed_rolls": 1, "rejected_rolls": 0, "total_points": 30}
    ]
    inventory = report(factory, "inventory-by-status")["rows"]
    assert inventory == [{"status": "inspected", "rolls": 1, "metres": 1500.0}]
    remnants = report(factory, "remnant-stock-by-colour")["rows"]
    assert remnants == [
        {"colour": "navy", "shade_lot": "S1", "status": "available", "remnants": 1, "metres": 50.0}
    ]


def test_lc_capa_finishing_and_shipment_reports(factory: Cli) -> None:
    seed(factory)
    lc = report(factory, "lc-by-status")["rows"]
    assert lc == [
        {"status": "pending", "milestones": 1, "amount_cents": 187500, "earliest_due": "2026-03-01"}
    ]
    capa = report(factory, "capa-by-status")["rows"]
    assert capa == [{"status": "open", "actions": 2, "overdue_actions": 1, "without_evidence": 2}]
    finishing = report(factory, "finishing-by-process-status")["rows"]
    assert finishing == [
        {"process": "wash", "status": "done", "entries": 1, "quantity": 1000, "defects": 0}
    ]
    paper = report(factory, "shipment-paper")["rows"]
    assert paper == [
        {
            "shipment": "SHP-1",
            "po": "PO-1",
            "quantity": 1000,
            "linked_pieces": 1000,
            "invoices": 1,
            "tracking_present": 1,
        }
    ]
