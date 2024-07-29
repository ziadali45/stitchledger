"""Order margin outcomes: penalty leakage, cash versus gross, bridge."""

from __future__ import annotations

from tests.conftest import Cli, make_invoice


def costs(cli: Cli) -> None:
    cli.ok(
        "cost-actual create",
        po_id="PO-1",
        category="fabric",
        amount_cents="3000.00",
        recorded_date="2026-03-01",
    )
    cli.ok(
        "cost-actual create",
        po_id="PO-1",
        category="labour",
        amount_cents="1500.00",
        recorded_date="2026-03-15",
    )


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
    factory.ok("debit-note create", code="DN-1", po_id="PO-1", issued_date="2026-04-16")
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
    factory.ok(
        "cost-actual create",
        po_id="PO-1",
        category="fabric",
        amount_cents="5600.00",
        recorded_date="2026-03-01",
    )
    code, margin, _ = factory.run("purchase-order", "margin", "--key", "PO-1")
    assert code == 1
    assert margin["verdict"] == "thin"
    assert margin["gross_margin_pct"] == "10.40"
    factory.ok(
        "cost-actual create",
        po_id="PO-1",
        category="freight",
        amount_cents="1000.00",
        recorded_date="2026-03-02",
    )
    code, margin, _ = factory.run("purchase-order", "margin", "--key", "PO-1")
    assert code == 1
    assert margin["verdict"] == "loss"
    assert margin["gross_margin_cents"] == -35000


def test_buyer_profitability_and_concentration(factory: Cli) -> None:
    costs(factory)
    factory.ok("buyer create", code="B-02", name="Second Buyer")
    factory.ok(
        "purchase-order create",
        code="PO-9",
        buyer_id="B-02",
        style_id="ST-100",
        quantity="1000",
        unit_price_cents="6.25",
        order_date="2026-01-06",
        ship_date="2026-04-02",
    )
    result = factory.ok("buyer profitability", key="B-01")
    assert result["orders"] == 1
    assert result["gross_margin_cents"] == 175000
    assert result["revenue_concentration_pct"] == "50.00"
    assert result["order_codes"] == ["PO-1"]


def test_margin_bridge_price_and_cost_gap(factory: Cli) -> None:
    costs(factory)
    factory.ok("penalty accrue", as_of="2026-04-15")
    code, bridge, _ = factory.run(
        "purchase-order", "margin-bridge", "--key", "PO-1", "--target-margin-bp", "3000"
    )
    assert code == 1
    assert bridge["costs_cents"] == 462500
    assert bridge["required_revenue_cents"] == 660714
    assert bridge["price_gap_cents"] == 35714
    assert bridge["price_gap_per_garment_cents"] == "35.71"
    # Allowed costs at 30% margin on 625000 = 437500; gap 25000.
    assert bridge["cost_reduction_needed_cents"] == 25000
    bridge = factory.ok("purchase-order margin-bridge", key="PO-1", target_margin_bp=2000)
    assert bridge["verdict"] == "already_at_target"
    assert bridge["cost_reduction_needed_cents"] == 0
