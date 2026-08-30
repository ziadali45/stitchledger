"""Lifetime-value/churn mode of ``buyer profitability``.

Oracle arithmetic is stated beside each figure: revenue/penalty/
invoice cents are the buyer's currency, costs USD cents converted
half-up once per order leg, projection legs rounded once each.
"""

from __future__ import annotations

import pytest
from tests.conftest import Cli


def _ship(factory: Cli, code: str) -> None:
    factory.ok("purchase-order transition", key=code, to="in_production")
    factory.ok("purchase-order transition", key=code, to="shipped")


def test_lifetime_projection_legs_and_value_at_risk(factory: Cli) -> None:
    # PO-0 (2025) and seeded PO-1 (2026-01-05): each 1000 x 625 =
    # 625000 revenue, target cost 1000 x 450 = 450000, margin 175000.
    factory.purchase_order(
        "PO-0", quantity=1000, order_date="2025-01-05", ship_date="2025-04-01")
    _ship(factory, "PO-0")
    result = factory.ok(
        "buyer profitability", key="B-01", lifetime_as_of="2026-02-04",
        lifetime_horizon_months=30, annual_retention_bp=8000,
        annual_discount_bp=1000)
    assert result["mode"] == "buyer_lifetime"
    assert result["verdict"] == "healthy"
    assert (result["currency"], result["fx_rate"]) == ("USD", "1")
    assert (result["retention_bp"], result["retention_source"]) == (8000, "stated")
    history = result["history"]
    assert history["order_codes"] == ["PO-0", "PO-1"]
    assert (history["revenue_cents"], history["cost_cents"]) == (1250000, 900000)
    assert (history["margin_cents"], history["margin_pct"]) == (350000, "28.00")
    assert history["avg_order_revenue_cents"] == 625000
    # 2025-01-05 -> 2026-02-04 is 395 days; last order 30 days ago,
    # one 365-day gap, so recency ratio 30/365 = 0.08.
    assert (history["tenure_days"], history["days_since_last_order"]) == (395, 30)
    assert (history["mean_gap_days"], history["max_gap_days"]) == ("365.00", 365)
    assert history["recency_ratio"] == "0.08"
    assert (history["open_orders"], history["open_revenue_cents"]) == (1, 625000)
    windows = result["windows"]
    assert windows["trailing_365"] == {
        "orders": 1, "revenue_cents": 625000, "margin_cents": 175000}
    assert windows["prior_365"] == windows["trailing_365"]
    assert windows["revenue_change_pct"] == "0.00"
    assert windows["annualisation"] == {
        "basis": "trailing_365", "denominator_days": 365,
        "base_annual_revenue_cents": 625000, "base_annual_margin_cents": 175000}
    # Only activity scores: one trailing order over a year's tenure.
    assert result["churn"]["score"] == 7 and result["churn"]["band"] == "low"
    assert {s["signal"]: s["points"] for s in result["churn"]["signals"]} == {
        "recency": 0, "trend": 0, "payment": 0, "activity": 7, "margin": 0}
    legs = result["projection"]["legs"]
    # Year 1 certain; year 2 x 0.8/1.1; remainder 6mo x 0.64/1.21/2.
    assert [leg["factor"] for leg in legs] == ["1.000000", "0.727273", "0.528926"]
    assert [leg["margin_cents"] for leg in legs] == [175000, 127273, 46281]
    assert [leg["revenue_cents"] for leg in legs] == [625000, 454545, 165289]
    assert legs[-1]["cumulative_margin_cents"] == 348554
    projection = result["projection"]
    assert projection["projected_margin_cents"] == 348554
    assert projection["projected_revenue_cents"] == 1244834
    # No churn: 175000 + 175000/1.1 + 175000/1.21/2, legs rounded.
    assert projection["no_churn_projected_margin_cents"] == 175000 + 159091 + 72314
    assert projection["value_at_risk_cents"] == 406405 - 348554
    assert projection["lifetime_value_cents"] == 350000 + 348554
    assert projection["lifetime_revenue_cents"] == 1250000 + 1244834


def test_dormant_buyer_churn_critical_and_derived_retention(factory: Cli) -> None:
    factory.buyer("B-OLD", name="Dormant Buyer")
    factory.purchase_order(
        "PO-A", buyer_id="B-OLD", quantity=1000,
        order_date="2023-01-10", ship_date="2023-04-01")
    factory.purchase_order(
        "PO-B", buyer_id="B-OLD", quantity=500,
        order_date="2023-07-10", ship_date="2023-10-01")
    _ship(factory, "PO-A")
    _ship(factory, "PO-B")
    factory.invoice(
        "INV-OLD", buyer_id="B-OLD", po_id="PO-A", amount_cents="6250.00",
        issued_date="2023-04-05", due_date="2023-05-20")
    result = factory.negative(
        "buyer profitability", key="B-OLD", lifetime_as_of="2026-01-10")
    assert result["verdict"] == "churn_critical"
    history = result["history"]
    # Revenue 625000 + 312500; cost 450000 + 225000; margin 262500.
    assert (history["revenue_cents"], history["margin_cents"]) == (937500, 262500)
    assert (history["tenure_days"], history["days_since_last_order"]) == (1096, 915)
    assert (history["mean_gap_days"], history["recency_ratio"]) == ("181.00", "5.06")
    assert result["windows"]["trailing_365"]["orders"] == 0
    assert result["windows"]["revenue_change_pct"] is None
    collections = result["collections"]
    assert (collections["invoiced_cents"], collections["collected_cents"]) == (625000, 0)
    assert (collections["overdue_cents"], collections["overdue_invoices"]) == (625000, 1)
    assert collections["collection_rate_pct"] == "0.00"
    # Recency 30 + dormant trend 25 + payment 20 + activity 15.
    assert {s["signal"]: s["points"] for s in result["churn"]["signals"]} == {
        "recency": 30, "trend": 25, "payment": 20, "activity": 15, "margin": 0}
    assert result["churn"]["score"] == 90
    # Derived retention 9500 - 70*90 = 3200; trailing base is zero.
    assert (result["retention_bp"], result["retention_source"]) == (3200, "derived")
    assert result["horizon_months"] == 12
    assert result["projection"]["projected_margin_cents"] == 0
    assert result["projection"]["lifetime_value_cents"] == 262500


def test_eur_mixed_currency_then_exact_cents_at_rate(factory: Cli) -> None:
    factory.buyer("B-EUR", name="Euro Buyer", currency="EUR")
    factory.purchase_order(
        "PO-EUR", buyer_id="B-EUR", quantity=10,
        order_date="2026-01-05", ship_date="2026-04-01")
    factory.create(
        "cost-actual", po_id="PO-EUR", amount_cents="100.01",
        recorded_date="2026-01-20")
    mixed = factory.negative(
        "buyer profitability", key="B-EUR", lifetime_as_of="2026-02-04")
    assert mixed["verdict"] == "mixed_currency"
    assert (mixed["currency"], mixed["fx_rate"]) == ("EUR", None)
    # Revenue 10 x 625 EUR cents; USD cost actual 10001 governs target.
    assert mixed["history"]["revenue_cents"] == 6250
    assert mixed["history"]["cost_usd_cents"] == 10001
    assert mixed["history"]["cost_cents"] is None
    assert mixed["history"]["margin_cents"] is None
    # Tenure 30 days annualises over the 90-day floor: 6250*365/90.
    assert mixed["windows"]["annualisation"]["basis"] == "tenure"
    assert mixed["windows"]["annualisation"]["denominator_days"] == 90
    assert mixed["projection"]["projected_revenue_cents"] == 25347
    assert mixed["projection"]["projected_margin_cents"] is None
    assert mixed["projection"]["lifetime_revenue_cents"] == 6250 + 25347
    assert mixed["projection"]["lifetime_value_cents"] is None
    assert mixed["churn"]["score"] == 0
    rated = factory.negative(
        "buyer profitability", key="B-EUR", lifetime_as_of="2026-02-04",
        fx_rate="0.925")
    assert rated["verdict"] == "loss_making"
    # Half-up once on the order leg: 10001 x 0.925 = 9250.925 -> 9251.
    assert rated["history"]["cost_cents"] == 9251
    assert rated["history"]["margin_cents"] == 6250 - 9251
    assert rated["history"]["margin_pct"] == "-48.02"
    # Base annual margin -3001*365/90 = -12171 (rounded); one leg.
    assert rated["windows"]["annualisation"]["base_annual_margin_cents"] == -12171
    assert rated["projection"]["projected_margin_cents"] == -12171
    assert rated["projection"]["lifetime_value_cents"] == -3001 - 12171


def test_point_in_time_exclusions(factory: Cli) -> None:
    factory.purchase_order(
        "PO-C", quantity=100, order_date="2025-06-01", ship_date="2025-09-01")
    factory.ok("purchase-order transition", key="PO-C", to="cancelled")
    factory.purchase_order(
        "PO-F", quantity=100, order_date="2027-01-01", ship_date="2027-04-01")
    # Actual and invoice both land after the as-of date: excluded.
    factory.create(
        "cost-actual", po_id="PO-1", amount_cents="9999.00",
        recorded_date="2026-03-01")
    factory.invoice(
        "INV-LATE", amount_cents="100.00",
        issued_date="2026-03-01", due_date="2026-04-01")
    result = factory.ok(
        "buyer profitability", key="B-01", lifetime_as_of="2026-02-04")
    assert result["verdict"] == "healthy" and result["churn"]["score"] == 0
    history = result["history"]
    assert history["order_codes"] == ["PO-1"]
    assert (history["excluded_cancelled"], history["excluded_future"]) == (1, 1)
    # Target cost governs: the late actual never entered.
    assert (history["cost_usd_cents"], history["margin_cents"]) == (450000, 175000)
    assert result["collections"]["invoices"] == 0
    # Tenure annualisation over 90 days: 625000*365/90, 175000*365/90.
    assert result["projection"]["projected_revenue_cents"] == 2534722
    assert result["projection"]["projected_margin_cents"] == 709722
    assert result["projection"]["lifetime_value_cents"] == 175000 + 709722
    assert (result["retention_bp"], result["retention_source"]) == (9500, "derived")


def test_no_history_uncosted_closed_and_on_hold(factory: Cli) -> None:
    factory.buyer("B-NEW", name="New Buyer")
    empty = factory.negative(
        "buyer profitability", key="B-NEW", lifetime_as_of="2026-02-04")
    assert empty["verdict"] == "no_history"
    assert empty["churn"] == {"score": None, "band": None, "signals": []}
    assert empty["history"]["orders"] == 0
    assert empty["history"]["avg_order_revenue_cents"] is None
    assert empty["retention_bp"] == 0
    assert empty["projection"]["lifetime_value_cents"] == 0

    factory.style("ST-FREE", name="Uncosted", category="dress",
                  smv_minutes="10", target_cost_cents="0")
    factory.buyer("B-FREE", name="Uncosted Buyer")
    factory.purchase_order(
        "PO-FREE", buyer_id="B-FREE", style_id="ST-FREE", quantity=100,
        order_date="2026-01-05", ship_date="2026-04-01")
    uncosted = factory.negative(
        "buyer profitability", key="B-FREE", lifetime_as_of="2026-02-04")
    assert uncosted["verdict"] == "incomplete_costs"
    assert uncosted["history"]["uncosted_orders"] == 1
    assert uncosted["history"]["margin_cents"] == 62500

    for code, status, verdict in (
            ("B-CLOSED", "closed", "closed"), ("B-HOLD", "on_hold", "churn_watch")):
        factory.buyer(code, name=f"{status} buyer")
        factory.purchase_order(
            f"PO-{status}", buyer_id=code, quantity=1000,
            order_date="2026-01-05", ship_date="2026-04-01")
        _ship(factory, f"PO-{status}")
        factory.ok("buyer transition", key=code, to=status)
        result = factory.negative(
            "buyer profitability", key=code, lifetime_as_of="2026-02-04",
            lifetime_horizon_months=24)
        assert result["verdict"] == verdict
        assert result["buyer_status"] == status
        assert result["churn"]["score"] == 0
        if status == "closed":
            # Derived retention zero: year 2 contributes nothing.
            assert result["retention_bp"] == 0
            legs = result["projection"]["legs"]
            assert [leg["margin_cents"] for leg in legs] == [709722, 0]
            assert result["projection"]["lifetime_value_cents"] == 175000 + 709722


@pytest.mark.parametrize("fields", [
    {"lifetime_horizon_months": 12},
    {"annual_retention_bp": 8000},
    {"annual_discount_bp": 500},
    {"lifetime_as_of": "2026-02-04", "forecast_months": 1},
    {"lifetime_as_of": "2026-02-04", "rank_styles": True},
    {"lifetime_as_of": "2026-02-04", "lifetime_horizon_months": 61},
    {"lifetime_as_of": "2026-02-04", "annual_retention_bp": 10001},
    {"lifetime_as_of": "2026-02-04", "annual_retention_bp": -2},
    {"lifetime_as_of": "2026-02-04", "annual_discount_bp": 10001},
    {"lifetime_as_of": "2026-02-04", "fx_rate": "0"},
])
def test_lifetime_refusals(factory: Cli, fields: dict[str, object]) -> None:
    payload = factory.unusable("buyer profitability", key="B-01", **fields)
    assert isinstance(payload, dict) and payload["error"] == "out_of_range"


def test_lifetime_bad_date_and_delegated_modes_unchanged(factory: Cli) -> None:
    payload = factory.unusable(
        "buyer profitability", key="B-01", lifetime_as_of="2026-13-01")
    assert isinstance(payload, dict) and payload["error"] == "bad_date"
    plain = factory.ok("buyer profitability", key="B-01")
    assert "mode" not in plain and plain["revenue_cents"] == 625000
    forecast = factory.ok(
        "buyer profitability", key="B-01", forecast_months=1)
    assert forecast["mode"] == "margin_forecast"
