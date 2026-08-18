"""Order margin outcomes: penalty leakage, cash versus gross, bridge."""

from __future__ import annotations

from tests.conftest import Cli, make_invoice


def costs(cli: Cli) -> None:
    cli.create("cost-actual", amount_cents="3000.00", recorded_date="2026-03-01")
    cli.create("cost-actual", category="labour", amount_cents="1500.00", recorded_date="2026-03-15")


def test_order_margin_healthy(factory: Cli) -> None:
    costs(factory)
    margin = factory.ok("purchase-order margin", key="PO-1")
    assert margin["revenue_cents"] == 625000
    assert margin["actual_cents"] == 450000
    assert margin["gross_margin_cents"] == 175000
    assert margin["gross_margin_pct"] == "28.00"
    assert margin["verdict"] == "healthy"
    fabric = margin["cost_categories"][0]
    assert fabric["category"] == "fabric"
    assert fabric["share_pct"] == "66.67"


def test_penalty_and_debit_leakage(factory: Cli) -> None:
    costs(factory)
    factory.ok("penalty accrue", as_of="2026-04-15")
    margin = factory.ok("purchase-order margin", key="PO-1")
    assert margin["penalty_open_cents"] == 12500
    assert margin["gross_margin_cents"] == 162500
    factory.debit_note()
    margin = factory.ok("purchase-order margin", key="PO-1")
    assert margin["debit_outstanding_cents"] == 12500
    # Gross margin counts penalty once (accrued or invoiced, not both).
    assert margin["gross_margin_cents"] == 162500


def test_cash_margin_tracks_collection(factory: Cli) -> None:
    costs(factory)
    make_invoice(factory)
    margin = factory.ok("purchase-order margin", key="PO-1")
    assert margin["invoiced_cents"] == 625000
    assert margin["collected_cents"] == 0
    assert margin["cash_margin_cents"] == -450000
    factory.ok("invoice pay", key="INV-1", amount="6250.00")
    margin = factory.ok("purchase-order margin", key="PO-1")
    assert margin["collected_cents"] == 625000
    assert margin["cash_margin_cents"] == 175000
    assert margin["uninvoiced_cents"] == 0


def test_thin_and_loss_verdicts(factory: Cli) -> None:
    factory.cost_actual(amount_cents="5600.00", recorded_date="2026-03-01")
    margin = factory.negative("purchase-order", "margin", "--key", "PO-1")
    assert margin["verdict"] == "thin"
    assert margin["gross_margin_pct"] == "10.40"
    factory.cost_actual(category="freight", amount_cents="1000.00", recorded_date="2026-03-02")
    margin = factory.negative("purchase-order", "margin", "--key", "PO-1")
    assert margin["verdict"] == "loss"
    assert margin["gross_margin_cents"] == -35000


def test_buyer_profitability_and_concentration(factory: Cli) -> None:
    costs(factory)
    factory.buyer("B-02", name="Second Buyer")
    factory.purchase_order(
        "PO-9", buyer_id="B-02", quantity="1000", order_date="2026-01-06", ship_date="2026-04-02"
    )
    buyer_profitability_result = factory.ok("buyer profitability", key="B-01")
    assert buyer_profitability_result["orders"] == 1
    assert buyer_profitability_result["gross_margin_cents"] == 175000
    assert buyer_profitability_result["revenue_concentration_pct"] == "50.00"
    assert buyer_profitability_result["order_codes"] == ["PO-1"]


def test_margin_bridge_price_and_cost_gap(factory: Cli) -> None:
    costs(factory)
    factory.ok("penalty accrue", as_of="2026-04-15")
    bridge = factory.negative(
        "purchase-order", "margin-bridge", "--key", "PO-1", "--target-margin-bp", "3000"
    )
    assert bridge["costs_cents"] == 462500
    assert bridge["required_revenue_cents"] == 660714
    assert bridge["price_gap_cents"] == 35714
    assert bridge["price_gap_per_garment_cents"] == "35.71"
    # Allowed costs at 30% margin on 625000 = 437500; gap 25000.
    assert bridge["cost_reduction_needed_cents"] == 25000
    bridge = factory.ok("purchase-order margin-bridge", key="PO-1", target_margin_bp=2000)
    assert bridge["verdict"] == "already_at_target"
    assert bridge["cost_reduction_needed_cents"] == 0


def test_non_usd_margin_needs_stated_fx_rate(factory: Cli) -> None:
    factory.buyer("B-EUR", name="Euro Buyer", currency="EUR")
    factory.purchase_order(
        "PO-EUR", buyer_id="B-EUR", quantity=1000,
        order_date="2026-01-06", ship_date="2026-04-02",
    )
    factory.create(
        "cost-actual", po_id="PO-EUR", amount_cents="3000.00",
        recorded_date="2026-03-01",
    )
    mixed = factory.negative("purchase-order margin", key="PO-EUR")
    assert mixed["verdict"] == "mixed_currency"
    assert mixed["currency"] == "EUR"
    assert mixed["revenue_amount"] == "6250.00"
    assert mixed["actual_usd_cents"] == 300000
    assert mixed["actual_cents"] is None
    assert mixed["gross_margin_cents"] is None
    # 0.92 EUR per USD: 300000 USD cents -> 276000 EUR cents.
    converted = factory.ok("purchase-order margin", key="PO-EUR", fx_rate="0.92")
    assert converted["actual_cents"] == 276000
    assert converted["gross_margin_cents"] == 349000
    assert converted["gross_margin_amount"] == "3490.00"
    assert converted["verdict"] == "healthy"
    bridge = factory.negative(
        "purchase-order margin-bridge", key="PO-EUR", target_margin_bp=3000
    )
    assert bridge["verdict"] == "mixed_currency"
    profitability = factory.negative("buyer profitability", key="B-EUR")
    assert profitability["verdict"] == "mixed_currency"
    assert profitability["revenue_concentration_pct"] == "100.00"
