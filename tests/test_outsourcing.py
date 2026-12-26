"""Vendor scorecard, exposure concentration and process-yield outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def order(
    factory: Cli,
    code: str,
    vendor: str,
    process: str,
    quantity: int,
    rate: str,
    *,
    sent: str = "2026-03-01",
    due: str = "2026-03-15",
) -> None:
    factory.subcontract_order(
        code,
        vendor=vendor,
        process=process,
        quantity=quantity,
        rate_cents_per_piece=rate,
        sent_date=sent,
        due_date=due,
    )


def receive(factory: Cli, code: str, received: int, rejected: int = 0) -> None:
    factory.ok("subcontract-order receive", key=code, received=received, rejected=rejected)


def _expand_po(factory: Cli, qty: int = 5000) -> None:
    """Increase PO-1 quantity so subcontract orders fit."""
    factory.ok(
        "order-amendment create", code="AMD-CAP", po_id="PO-1", kind="quantity", new_quantity=qty
    )
    factory.ok("order-amendment approve", key="AMD-CAP")
    factory.ok("order-amendment apply", key="AMD-CAP")


def test_vendor_scorecard_preferred_and_probation(factory: Cli) -> None:
    _expand_po(factory)
    empty = factory.ok("subcontract vendor-scorecard", as_of="2026-03-31")
    assert empty["verdict"] == "no_vendors"
    assert empty["rows"] == []
    order(factory, "SUB-GOOD", "GoodCo", "printing", 500, "0.80")
    receive(factory, "SUB-GOOD", 490, 10)
    order(factory, "SUB-BAD-1", "BadCo", "embroidery", 500, "1.00", due="2026-03-10")
    receive(factory, "SUB-BAD-1", 300, 100)
    order(factory, "SUB-BAD-2", "BadCo", "embroidery", 500, "1.00", due="2026-03-10")
    vendor_scorecard_payload = factory.negative("subcontract vendor-scorecard", as_of="2026-03-31")
    assert vendor_scorecard_payload["verdict"] == "probation_present"
    assert vendor_scorecard_payload["weights"] == {"quality": 50, "delivery": 30, "completion": 20}
    assert vendor_scorecard_payload["probation"] == ["BadCo"]
    good, bad = vendor_scorecard_payload["rows"]
    # GoodCo: quality 50 x 490/500 = 49, delivery 30, completion 20.
    assert good["vendor"] == "GoodCo"
    assert good["score"] == "99.00"
    assert good["band"] == "preferred"
    assert good["reject_rate_pct"] == "2.00"
    assert good["payable_cents"] == 39200
    assert good["components"] == {
        "quality_points": "49.00",
        "delivery_points": "30.00",
        "completion_points": "20.00",
    }
    # BadCo: quality 50 x 300/400 = 37.50, delivery 30 - 2x10 = 10,
    # completion 20 x 400/1000 due pieces = 8. Total 55.50.
    assert bad["vendor"] == "BadCo"
    assert bad["orders"] == 2
    assert bad["sent"] == 1000
    assert bad["outstanding"] == 600
    assert bad["reject_rate_pct"] == "25.00"
    assert bad["overdue_orders"] == 2
    assert bad["max_days_late"] == 21
    assert bad["due_completion_pct"] == "40.00"
    assert bad["score"] == "55.50"
    assert bad["band"] == "probation"


def test_vendor_scorecard_unproven_vendor(factory: Cli) -> None:
    order(factory, "SUB-FUTURE", "FutureCo", "washing", 200, "0.50", due="2026-04-15")
    vendor_scorecard_payload = factory.ok("subcontract vendor-scorecard", as_of="2026-03-31")
    assert vendor_scorecard_payload["verdict"] == "acceptable_present"
    (vendor_scorecard_row,) = vendor_scorecard_payload["rows"]
    # Half quality points unproven, full delivery, nothing due yet.
    assert vendor_scorecard_row["components"] == {
        "quality_points": "25.00",
        "delivery_points": "30.00",
        "completion_points": "20.00",
    }
    assert vendor_scorecard_row["score"] == "75.00"
    assert vendor_scorecard_row["band"] == "acceptable"
    assert vendor_scorecard_row["due_completion_pct"] == "100.00"
    assert vendor_scorecard_row["max_days_late"] == 0


def test_subcontract_exposure_overdue_value(factory: Cli) -> None:
    _expand_po(factory)
    empty = factory.ok("subcontract exposure", as_of="2026-03-31")
    assert empty["verdict"] == "no_exposure"
    assert empty["total_outstanding"] == 0
    assert empty["top_vendor"] is None
    order(factory, "SUB-A", "Alpha", "sewing", 1000, "0.50", due="2026-03-10")
    receive(factory, "SUB-A", 200)
    order(factory, "SUB-B", "Beta", "finishing", 500, "1.00", due="2026-04-10")
    receive(factory, "SUB-B", 100, 50)
    subcontract_exposure_payload = factory.negative("subcontract exposure", as_of="2026-03-31")
    assert subcontract_exposure_payload["verdict"] == "overdue_exposure"
    assert subcontract_exposure_payload["total_outstanding"] == 1150
    assert subcontract_exposure_payload["overdue_outstanding"] == 800
    assert subcontract_exposure_payload["total_payable_cents"] == 20000
    # Outstanding value: 800 x 50c + 350 x 100c = 75,000c.
    assert subcontract_exposure_payload["total_outstanding_value_cents"] == 75000
    assert subcontract_exposure_payload["top_vendor"] == "Alpha"
    assert subcontract_exposure_payload["top_share_pct"] == "69.57"
    alpha, beta = subcontract_exposure_payload["rows"]
    assert alpha["share_pct"] == "69.57"
    assert alpha["overdue_orders"] == 1
    assert alpha["oldest_due"] == "2026-03-10"
    assert alpha["next_due"] is None
    assert beta["outstanding"] == 350
    assert beta["share_pct"] == "30.43"
    assert beta["next_due"] == "2026-04-10"


def test_subcontract_exposure_concentration_then_spread(factory: Cli) -> None:
    _expand_po(factory)
    order(factory, "SUB-A", "Alpha", "sewing", 800, "0.50", due="2026-04-10")
    order(factory, "SUB-B", "Beta", "sewing", 200, "0.50", due="2026-04-10")
    subcontract_exposure_payload = factory.negative("subcontract exposure", as_of="2026-03-31")
    assert subcontract_exposure_payload["verdict"] == "concentrated_exposure"
    assert subcontract_exposure_payload["top_share_pct"] == "80.00"
    order(factory, "SUB-C", "Gamma", "sewing", 800, "0.50", due="2026-04-10")
    subcontract_exposure_payload = factory.ok("subcontract exposure", as_of="2026-03-31")
    assert subcontract_exposure_payload["verdict"] == "spread_exposure"
    assert subcontract_exposure_payload["total_outstanding"] == 1800
    assert subcontract_exposure_payload["top_share_pct"] == "44.44"
    subcontract_exposure_payload = factory.negative("subcontract exposure", as_of="2026-04-11")
    assert subcontract_exposure_payload["verdict"] == "overdue_exposure"
    assert subcontract_exposure_payload["overdue_outstanding"] == 1800


def test_process_yield_effective_cost(factory: Cli) -> None:
    _expand_po(factory)
    empty = factory.ok("subcontract process-yield", period="2026-02")
    assert empty["verdict"] == "no_orders"
    assert empty["rows"] == []
    order(factory, "SUB-P", "PrintCo", "printing", 500, "0.80")
    receive(factory, "SUB-P", 450, 50)
    order(factory, "SUB-E", "EmbCo", "embroidery", 500, "1.00")
    receive(factory, "SUB-E", 490, 10)
    order(factory, "SUB-W", "WashCo", "washing", 200, "0.50")
    receive(factory, "SUB-W", 198, 2)
    process_yield_payload = factory.negative(
        "subcontract process-yield", period="2026-03", reject_handling_cents_per_piece=20
    )
    assert process_yield_payload["verdict"] == "high_reject_present"
    assert process_yield_payload["total_sent"] == 1200
    assert process_yield_payload["total_received"] == 1138
    assert process_yield_payload["total_rejected"] == 62
    assert process_yield_payload["total_payable_cents"] == 94900
    printing, embroidery, washing = process_yield_payload["rows"]
    assert printing["process"] == "printing"
    assert printing["yield_pct"] == "90.00"
    assert printing["reject_rate_pct"] == "10.00"
    assert printing["state"] == "high_reject"
    assert printing["contracted_cents_per_accepted"] == "80.00"
    # (36,000 + 50 x 20) / 450 = 82.22c per accepted piece.
    assert printing["effective_cents_per_accepted"] == "82.22"
    assert embroidery["reject_rate_pct"] == "2.00"
    assert embroidery["state"] == "watch"
    # (49,000 + 10 x 20) / 490 = 100.41c.
    assert embroidery["effective_cents_per_accepted"] == "100.41"
    assert washing["reject_rate_pct"] == "1.00"
    assert washing["state"] == "yield_ok"
    # (9,900 + 2 x 20) / 198 = 50.20c.
    assert washing["effective_cents_per_accepted"] == "50.20"
    process_yield_refused = factory.unusable("subcontract", "process-yield", "--period", "2026-13")
    assert process_yield_refused["error"] == "bad_period"


def test_outsourcing_reports(factory: Cli) -> None:
    _expand_po(factory)
    order(factory, "SUB-GOOD", "GoodCo", "printing", 500, "0.80")
    receive(factory, "SUB-GOOD", 490, 10)
    order(factory, "SUB-BAD", "BadCo", "embroidery", 500, "1.00", due="2026-03-10")
    receive(factory, "SUB-BAD", 300, 100)
    order(
        factory,
        "SUB-BAD-FEB",
        "BadCo",
        "embroidery",
        200,
        "1.20",
        sent="2026-02-01",
        due="2026-02-15",
    )
    receive(factory, "SUB-BAD-FEB", 180, 20)
    yields = factory.ok("report run", name="subcontract-yield-by-vendor-month", as_of="2026-03-31")
    assert [
        (
            outsourcing_reports_row["vendor"],
            outsourcing_reports_row["month"],
            outsourcing_reports_row["yield_pct"],
            outsourcing_reports_row["reject_rate_pct"],
        )
        for outsourcing_reports_row in yields["rows"]
    ] == [
        ("BadCo", "2026-03", "60.00", "25.00"),
        ("GoodCo", "2026-03", "98.00", "2.00"),
        ("BadCo", "2026-02", "90.00", "10.00"),
    ]
    overdue = factory.ok("report run", name="subcontract-overdue-by-vendor", as_of="2026-03-31")
    (outsourcing_reports_row,) = overdue["rows"]
    assert outsourcing_reports_row["vendor"] == "BadCo"
    assert outsourcing_reports_row["overdue_orders"] == 1
    assert outsourcing_reports_row["overdue_outstanding"] == 100
    assert outsourcing_reports_row["outstanding_value_cents"] == 10000
    assert outsourcing_reports_row["oldest_due"] == "2026-03-10"
    assert outsourcing_reports_row["max_days_late"] == 21
    rates = factory.ok("report run", name="subcontract-process-rate-book", as_of="2026-03-31")
    embroidery, printing = rates["rows"]
    assert embroidery["process"] == "embroidery"
    assert embroidery["vendors"] == 1
    assert embroidery["orders"] == 2
    assert embroidery["sent"] == 700
    assert embroidery["min_rate_cents"] == 100
    assert embroidery["max_rate_cents"] == 120
    # Sent-weighted: (500 x 100 + 200 x 120) / 700 = 105.71c.
    assert embroidery["sent_weighted_rate_cents"] == 105.71
    assert embroidery["payable_cents"] == 51600
    assert printing["sent_weighted_rate_cents"] == 80.0
    assert printing["payable_cents"] == 39200
