"""Margin forecast mode of ``buyer profitability``: months x FX scenarios.

Oracle arithmetic is stated beside each figure: revenue and penalty
are buyer-currency cents, costs USD cents (greater of actuals and
quantity x style target), converted half-up once per month leg.
"""

from __future__ import annotations

from tests.conftest import Cli


def test_forecast_months_scenarios_and_totals_foot(factory: Cli) -> None:
    # PO-1 (Apr): 1000 x 625 = 625000 revenue; actuals 300000 below
    # target 1000 x 450 = 450000, so 150000 estimated remainder.
    factory.cost_actual(amount_cents="3000.00", recorded_date="2026-03-01")
    # PO-2 (May): 500 x 625 = 312500; actuals 260000 above target
    # 500 x 450 = 225000, so the actual leg governs.
    factory.purchase_order("PO-2", quantity=500, order_date="2026-02-01", ship_date="2026-05-15")
    factory.create("cost-actual", po_id="PO-2", amount_cents="2600.00", recorded_date="2026-03-02")
    # Outside the Apr-May horizon, and excluded by status.
    factory.purchase_order("PO-3", quantity=100, order_date="2026-02-01", ship_date="2026-07-01")
    factory.purchase_order("PO-4", quantity=100, order_date="2026-02-01", ship_date="2026-04-20")
    factory.ok("purchase-order transition", key="PO-4", to="cancelled")
    result = factory.ok(
        "buyer profitability",
        key="B-01",
        forecast_months=2,
        forecast_from="2026-04",
        fx_scenarios="base=1,weak=1.10",
    )
    assert result["mode"] == "margin_forecast"
    assert result["verdict"] == "healthy"
    assert (result["forecast_from"], result["forecast_to"]) == ("2026-04", "2026-05")
    april, may = result["months"]
    assert april["order_codes"] == ["PO-1"]
    assert (april["revenue_cents"], april["actual_usd_cents"]) == (625000, 300000)
    assert (april["estimated_usd_cents"], april["cost_usd_cents"]) == (150000, 450000)
    assert (april["orders_estimated"], april["orders_actual"]) == (1, 0)
    base, weak = april["scenarios"]
    assert (base["cost_cents"], base["margin_cents"], base["margin_pct"]) == (
        450000,
        175000,
        "28.00",
    )
    # 450000 x 1.10 = 495000; margin 130000 = 20.80% of 625000.
    assert (weak["cost_cents"], weak["margin_cents"], weak["margin_pct"]) == (
        495000,
        130000,
        "20.80",
    )
    # Break-even 625000/450000 = 1.388889, 3888.89bp above base rate 1.
    assert base["break_even_fx_rate"] == "1.388889"
    assert base["fx_headroom_bp"] == "3888.89"
    assert (may["revenue_cents"], may["cost_usd_cents"], may["orders_actual"]) == (
        312500,
        260000,
        1,
    )
    may_base, may_weak = may["scenarios"]
    assert (may_base["margin_cents"], may_base["margin_pct"]) == (52500, "16.80")
    assert may_base["cumulative_margin_cents"] == 227500
    assert (may_weak["margin_cents"], may_weak["cumulative_margin_cents"]) == (26500, 156500)
    totals = result["totals"]
    assert (totals["orders"], totals["revenue_cents"], totals["cost_usd_cents"]) == (
        2,
        937500,
        710000,
    )
    base_total, weak_total = result["scenario_totals"]
    # Totals foot from monthly legs: 175000 + 52500, 130000 + 26500.
    assert (base_total["margin_cents"], base_total["margin_pct"]) == (227500, "24.27")
    assert (weak_total["margin_cents"], weak_total["margin_pct"]) == (156500, "16.69")
    assert base_total["loss_months"] == []
    assert base_total["worst_month_margin_cents"] == 52500
    # Break-even 937500/710000 = 1.320423 (rounded), headroom 3204.23bp.
    assert base_total["break_even_fx_rate"] == "1.320423"
    assert base_total["fx_headroom_bp"] == "3204.23"
    assert result["outside_horizon"] == {
        "orders": 1,
        "revenue_cents": 62500,
        "before": 0,
        "after": 1,
    }
    assert result["excluded_orders"] == 1
    assert result["excluded_statuses"] == ["cancelled"]


def test_eur_scenarios_exact_cents_and_half_up(factory: Cli) -> None:
    factory.buyer("B-EUR", name="Euro Buyer", currency="EUR")
    factory.purchase_order(
        "PO-EUR", buyer_id="B-EUR", quantity=1000, order_date="2026-01-06", ship_date="2026-04-02"
    )
    factory.create(
        "cost-actual", po_id="PO-EUR", amount_cents="3000.00", recorded_date="2026-03-01"
    )
    result = factory.ok(
        "buyer profitability", key="B-EUR", forecast_months=1, fx_scenarios="base=0.92,cheap=0.85"
    )
    assert result["currency"] == "EUR" and result["cost_currency"] == "USD"
    # Default start is the earliest open ship month.
    assert result["forecast_from"] == "2026-04"
    (april,) = result["months"]
    assert april["revenue_cents"] == 625000 and april["cost_usd_cents"] == 450000
    base, cheap = april["scenarios"]
    # 450000 USD cents x 0.92 = 414000 EUR cents; x 0.85 = 382500.
    assert (base["cost_cents"], base["margin_cents"], base["margin_pct"]) == (
        414000,
        211000,
        "33.76",
    )
    assert (cheap["cost_cents"], cheap["margin_cents"]) == (382500, 242500)
    # Half-up once on the leg: 10001 x 0.925 = 9250.925 -> 9251.
    factory.purchase_order(
        "PO-EUR2", buyer_id="B-EUR", quantity=10, order_date="2026-02-01", ship_date="2026-05-02"
    )
    factory.create(
        "cost-actual", po_id="PO-EUR2", amount_cents="100.01", recorded_date="2026-03-02"
    )
    may = factory.negative(
        "buyer profitability",
        key="B-EUR",
        forecast_months=1,
        forecast_from="2026-05",
        fx_scenarios="base=0.925",
    )
    assert may["verdict"] == "loss"
    (leg,) = may["months"][0]["scenarios"]
    assert leg["cost_cents"] == 9251
    assert leg["margin_cents"] == 6250 - 9251
    assert may["scenario_totals"][0]["loss_months"] == ["2026-05"]


def test_mixed_currency_and_uncosted_state_no_margin(factory: Cli) -> None:
    factory.buyer("B-EUR", name="Euro Buyer", currency="EUR")
    factory.purchase_order(
        "PO-EUR", buyer_id="B-EUR", quantity=1000, order_date="2026-01-06", ship_date="2026-04-02"
    )
    mixed = factory.negative(
        "buyer profitability", key="B-EUR", forecast_months=2, forecast_from="2026-04"
    )
    assert mixed["verdict"] == "mixed_currency"
    assert mixed["scenario_totals"] == []
    april, may = mixed["months"]  # zero-filled horizon
    assert april["revenue_cents"] == 625000 and april["cost_usd_cents"] == 450000
    assert april["scenarios"] == []
    assert (may["orders"], may["revenue_cents"]) == (0, 0)
    # A style with no target cost and no actuals is uncosted: the
    # month and horizon state no margin instead of flattering it.
    factory.style(
        "ST-0", name="Uncosted", category="dress", smv_minutes="10", target_cost_cents="0.00"
    )
    factory.purchase_order(
        "PO-9", style_id="ST-0", quantity=100, order_date="2026-02-01", ship_date="2026-04-10"
    )
    incomplete = factory.negative(
        "buyer profitability", key="B-01", forecast_months=1, forecast_from="2026-04"
    )
    assert incomplete["verdict"] == "incomplete_costs"
    (month,) = incomplete["months"]
    assert (month["uncosted_orders"], month["uncosted_revenue_cents"]) == (1, 62500)
    assert month["scenarios"][0]["margin_cents"] is None
    assert incomplete["scenario_totals"][0]["margin_cents"] is None


def test_default_leaf_unchanged_and_forecast_refusals(factory: Cli) -> None:
    plain = factory.ok("buyer profitability", key="B-01")
    assert "mode" not in plain and "months" not in plain
    assert plain["revenue_cents"] == 625000
    for fields in (
        {"forecast_from": "2026-04"},
        {"fx_scenarios": "base=1"},
        {"forecast_months": 25},
        {"forecast_months": 1, "forecast_from": "2026-13"},
        {"forecast_months": 1, "fx_rate": "1", "fx_scenarios": "base=1"},
        {"forecast_months": 1, "fx_scenarios": "base=1,base=2"},
        {"forecast_months": 1, "fx_scenarios": "Base=1"},
        {"forecast_months": 1, "fx_scenarios": "base=0"},
    ):
        refused = factory.unusable("buyer profitability", key="B-01", **fields)
        assert refused["error"] == "out_of_range", fields
    empty = factory.negative(
        "buyer profitability", key="B-01", forecast_months=1, forecast_from="2027-01"
    )
    assert empty["verdict"] == "no_open_orders"
    assert empty["outside_horizon"]["before"] == 1
