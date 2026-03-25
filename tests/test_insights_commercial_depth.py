"""Commercial-depth reports over seeded finance records."""

from __future__ import annotations

from tests.conftest import Cli, make_invoice


def _only(factory: Cli, name: str, as_of: str = "2026-05-01") -> dict:
    report = factory.ok("report run", name=name, as_of=as_of)
    assert report["total"] == 1, (name, report["rows"])
    return report["rows"][0]


def test_currency_and_terms_reports(factory: Cli) -> None:
    make_invoice(factory, amount="1000.00")
    factory.ok("invoice pay", key="INV-1", amount="250.00")
    exposure = _only(factory, "invoice-currency-exposure")
    assert exposure == {"currency": "USD", "invoices": 1,
                        "outstanding_cents": 75000, "share_pct": "100.00"}
    partial = _only(factory, "invoice-partial-payment-profile")
    assert partial["paid_pct"] == "25.00"
    terms = _only(factory, "buyer-terms-weighted-exposure")
    assert terms["weighted_terms_days"] == "30.0"
    orders = _only(factory, "open-order-value-by-currency")
    assert orders["value_cents"] == 625000
    assert orders["share_pct"] == "100.00"


def test_margin_and_payable_reports(factory: Cli) -> None:
    factory.cost_actual(amount_cents="1000.00")
    margin = _only(factory, "order-margin-after-actuals")
    assert margin["value_cents"] == 625000
    assert margin["actual_cost_cents"] == 100000
    assert margin["margin_pct"] == "84.00"
    factory.subcontract_order(
        "SUB-R", vendor="WashCo", process="washing", quantity=100,
        rate_cents_per_piece="0.40",
    )
    factory.ok("subcontract-order receive", key="SUB-R", received=90, rejected=10)
    payable = _only(factory, "subcontract-payable-by-vendor")
    assert payable["payable_cents"] == 3600
    assert payable["reject_pct"] == "10.00"


def test_freight_and_booking_reports(factory: Cli) -> None:
    factory.freight_quote("FQ-R1", rate_cents_per_cbm="10.00", transit_days=20,
                          valid_until="2026-12-31")
    factory.freight_quote("FQ-R2", carrier="Other", rate_cents_per_cbm="12.00",
                          transit_days=22, valid_until="2026-12-31")
    lane = _only(factory, "freight-lane-rate-spread")
    assert lane["best_rate_cents"] == 1000
    assert lane["spread_bp"] == "2000"
    factory.shipment_booking("BK-R", cutoff_date="2026-05-03", etd="2026-05-10",
                             eta="2026-06-01")
    risk = _only(factory, "booking-cutoff-risk-by-carrier")
    assert risk["bookings"] == 1
    assert risk["cutoff_passed"] == 0
