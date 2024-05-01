"""Third insight-report batch: exact rows over seeded data."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, make_bundle, make_invoice, pack

NEW_REPORTS = [
    "orders-by-buyer-status",
    "style-order-book",
    "fabric-by-shade-lot",
    "roll-ageing",
    "trim-stock-value",
    "bundles-by-colour-size",
    "production-by-order",
    "hourly-output-profile",
    "inspections-by-kind",
    "rework-by-defect",
    "cartons-by-order",
    "invoices-by-buyer-status",
    "certificates-by-kind",
    "tna-by-owner",
]


def report(factory: Cli, name: str, as_of: str = "2026-03-20") -> dict:
    return factory.ok("report run", name=name, as_of=as_of)


def produce(factory: Cli, hour: int, produced: int, defects: int) -> None:
    factory.ok(
        "production-entry create",
        line_id="L-1",
        po_id="PO-1",
        entry_date="2026-03-19",
        hour=hour,
        produced=produced,
        defects=defects,
        operators_present=25,
    )


def seed(factory: Cli) -> None:
    factory.ok(
        "trim-stock create",
        code="TRM-1",
        item_code="LBL-1",
        description="Care labels",
        quantity=500,
        unit="piece",
        unit_cost_cents="0.10",
    )
    factory.ok("trim-stock transition", key="TRM-1", to="low")
    make_bundle(factory, quantity=50)
    produce(factory, 9, 400, 4)
    produce(factory, 10, 100, 1)
    accept_final(factory)
    factory.ok(
        "rework-order create",
        code="RW-1",
        bundle_id="BND-1",
        defect_code="OPEN-SEAM",
        quantity=40,
        opened_date="2026-03-18",
    )
    pack(factory)
    make_invoice(factory)
    factory.ok(
        "certificate create",
        code="CERT-1",
        kind="social_audit",
        issuer="Example Audits",
        issued_date="2025-08-01",
        expiry_date="2026-08-01",
    )
    factory.ok(
        "certificate create",
        code="CERT-2",
        kind="quality_system",
        issuer="Example Audits",
        issued_date="2025-04-15",
        expiry_date="2026-04-15",
    )
    factory.ok(
        "tna-task create",
        po_id="PO-1",
        name="Fabric in house",
        owner="amina",
        planned_date="2026-03-01",
    )


def test_every_batch3_report_runs(factory: Cli) -> None:
    seed(factory)
    listing = factory.ok("report list")
    assert listing["total"] == 52
    names = {row["name"] for row in listing["rows"]}
    assert set(NEW_REPORTS) <= names
    for name in NEW_REPORTS:
        result = report(factory, name)
        assert result["report"] == name
        assert result["total"] == len(result["rows"])


def test_order_and_style_reports(factory: Cli) -> None:
    seed(factory)
    rows = report(factory, "orders-by-buyer-status")["rows"]
    assert rows == [
        {"buyer": "B-01", "status": "confirmed", "orders": 1, "pieces": 1000, "value_cents": 625000}
    ]
    styles = report(factory, "style-order-book")["rows"]
    assert styles[0]["style"] == "ST-100"
    assert styles[0]["open_orders"] == 1
    assert styles[0]["pieces"] == 1000
    assert str(styles[0]["smv_minutes"]) == "12.5"


def test_fabric_and_trim_reports(factory: Cli) -> None:
    seed(factory)
    shade = report(factory, "fabric-by-shade-lot")["rows"]
    assert shade == [
        {
            "fabric_code": "FAB-1",
            "colour": "navy",
            "shade_lot": "S1",
            "status": "received",
            "rolls": 1,
            "length_m": 1500.0,
        }
    ]
    ageing = report(factory, "roll-ageing")["rows"]
    assert ageing[0]["roll"] == "R-1"
    assert ageing[0]["age_days"] == 69
    trim = report(factory, "trim-stock-value")["rows"]
    assert trim == [
        {
            "item_code": "LBL-1",
            "unit": "piece",
            "stock_rows": 1,
            "quantity": 500,
            "value_cents": 5000,
            "low_rows": 1,
        }
    ]


def test_production_reports(factory: Cli) -> None:
    seed(factory)
    bundles = report(factory, "bundles-by-colour-size")["rows"]
    assert bundles == [{"colour": "navy", "size": "M", "stage": "cut", "bundles": 1, "pieces": 50}]
    production = report(factory, "production-by-order")["rows"]
    assert production[0]["po"] == "PO-1"
    assert production[0]["produced"] == 500
    assert production[0]["defects"] == 5
    assert production[0]["defect_rate_pct"] == 1.0
    hourly = report(factory, "hourly-output-profile")["rows"]
    assert [(row["hour"], row["produced"]) for row in hourly] == [(9, 400), (10, 100)]


def test_quality_and_packing_reports(factory: Cli) -> None:
    seed(factory)
    inspections = report(factory, "inspections-by-kind")["rows"]
    assert inspections == [
        {
            "kind": "final",
            "status": "closed",
            "result": "accept",
            "lots": 1,
            "sampled": 80,
            "defects": 3,
        }
    ]
    rework = report(factory, "rework-by-defect")["rows"]
    assert rework == [{"defect_code": "OPEN-SEAM", "status": "open", "orders": 1, "pieces": 40}]
    cartons = report(factory, "cartons-by-order")["rows"]
    assert cartons[0]["cartons"] == 1
    assert cartons[0]["pieces"] == 1000
    assert cartons[0]["gross_weight_kg"] == 420.0
    assert cartons[0]["held_cartons"] == 0


def test_finance_and_compliance_reports(factory: Cli) -> None:
    seed(factory)
    invoices = report(factory, "invoices-by-buyer-status")["rows"]
    assert invoices == [
        {
            "buyer": "B-01",
            "status": "issued",
            "invoices": 1,
            "amount_cents": 625000,
            "paid_cents": 0,
            "outstanding_cents": 625000,
        }
    ]
    certificates = {row["kind"]: row for row in report(factory, "certificates-by-kind")["rows"]}
    assert certificates["social_audit"]["expiring_90d"] == 0
    assert certificates["quality_system"]["expiring_90d"] == 1
    assert certificates["quality_system"]["earliest_expiry"] == "2026-04-15"
    tna = report(factory, "tna-by-owner")["rows"]
    assert tna == [
        {
            "owner": "amina",
            "status": "pending",
            "tasks": 1,
            "overdue_tasks": 1,
            "earliest_planned": "2026-03-01",
        }
    ]
