"""Style profitability ranking mode of ``buyer profitability``.

Oracle arithmetic is stated beside each figure: revenue and penalty
are buyer-currency cents, costs USD cents (greater of actuals and
quantity x style target), converted half-up once per style leg.
"""

from __future__ import annotations

from tests.conftest import Cli


def seed_book(factory: Cli) -> None:
    # ST-100 (seeded PO-1): 1000 x 625 = 625000 revenue; actuals
    # 300000 below target 1000 x 450 = 450000, so 150000 estimated.
    factory.cost_actual(amount_cents="3000.00", recorded_date="2026-03-01")
    # ST-200: 500 x 500 = 250000; actuals 125000 above target
    # 500 x 200 = 100000, so the actual leg governs.
    factory.style("ST-200", name="Slim shirt", target_cost_cents="2.00")
    factory.purchase_order(
        "PO-2", style_id="ST-200", quantity=500, unit_price_cents="5.00",
        order_date="2026-02-01", ship_date="2026-05-15",
    )
    factory.create(
        "cost-actual", po_id="PO-2", amount_cents="1250.00",
        recorded_date="2026-03-02",
    )
    factory.invoice("INV-2", po_id="PO-2", amount_cents="1000.00")
    factory.ok("invoice pay", key="INV-2", amount="400.00")
    # ST-300: 100 x 500 = 50000; no actuals, target 100 x 600 =
    # 60000 estimated, plus one late week at 100bp = 500 penalty.
    factory.style("ST-300", name="Heavy coat", target_cost_cents="6.00")
    factory.purchase_order(
        "PO-3", style_id="ST-300", quantity=100, unit_price_cents="5.00",
        order_date="2026-02-01", ship_date="2026-03-25",
        penalty_bp_per_week=100,
    )
    factory.ok("penalty accrue", as_of="2026-04-01")
    # Debit note invoices the accrued week: 500 outstanding.
    factory.debit_note("DN-3", po_id="PO-3")
    # Cancelled: excluded, counted, never ranked.
    factory.purchase_order(
        "PO-4", style_id="ST-200", quantity=10, unit_price_cents="5.00",
        order_date="2026-02-01", ship_date="2026-05-20",
    )
    factory.ok("purchase-order transition", key="PO-4", to="cancelled")


def test_ranking_by_margin_exact_cents_and_totals_foot(factory: Cli) -> None:
    seed_book(factory)
    result = factory.ok("buyer profitability", key="B-01", rank_styles=True)
    assert result["mode"] == "style_profit_ranking"
    assert result["verdict"] == "healthy" and result["rank_by"] == "margin"
    rows = result["styles"]
    assert [row["style_code"] for row in rows] == ["ST-100", "ST-200", "ST-300"]
    assert [row["rank"] for row in rows] == [1, 2, 3]
    tee, shirt, coat = rows
    # 625000 - 450000 = 175000 (28.00%); 250000 - 125000 = 125000
    # (50.00%); 50000 - 60000 - 500 penalty = -10500 (-21.00%).
    assert (tee["profit_cents"], tee["margin_pct"]) == (175000, "28.00")
    assert (tee["actual_usd_cents"], tee["estimated_usd_cents"]) == (300000, 150000)
    assert (tee["orders_actual"], tee["orders_estimated"]) == (0, 1)
    assert (shirt["profit_cents"], shirt["margin_pct"]) == (125000, "50.00")
    assert (shirt["actual_usd_cents"], shirt["estimated_usd_cents"]) == (125000, 0)
    assert (shirt["collected_cents"], shirt["debit_outstanding_cents"]) == (40000, 0)
    assert coat["debit_outstanding_cents"] == 500
    assert (coat["profit_cents"], coat["margin_pct"]) == (-10500, "-21.00")
    assert (coat["penalty_open_cents"], coat["verdict"]) == (500, "loss")
    # Per garment: 175000/1000, 125000/500, -10500/100.
    assert [row["profit_per_garment_cents"] for row in rows] == [
        "175.00", "250.00", "-105.00"]
    # Revenue shares of 925000; profit shares of positive 300000.
    assert [row["revenue_share_pct"] for row in rows] == ["67.57", "27.03", "5.41"]
    assert [row["profit_share_pct"] for row in rows] == ["58.33", "41.67", "-3.50"]
    # Cumulative against costed profit 289500.
    assert [row["cumulative_profit_cents"] for row in rows] == [175000, 300000, 289500]
    assert rows[1]["cumulative_profit_share_pct"] == "103.63"
    # Healthy gap: coat needs ceil(50000 x 15%) = 7500, made -10500.
    assert [row["healthy_gap_cents"] for row in rows] == [0, 0, 18000]
    totals = result["totals"]
    assert (totals["styles"], totals["orders"], totals["quantity"]) == (3, 3, 1600)
    assert (totals["revenue_cents"], totals["cost_usd_cents"]) == (925000, 635000)
    assert (totals["penalty_open_cents"], totals["profit_cents"]) == (500, 289500)
    assert totals["margin_pct"] == "31.30"  # 289500 / 925000
    assert (totals["positive_profit_cents"], totals["loss_profit_cents"]) == (300000, -10500)
    assert (totals["healthy_styles"], totals["loss_styles"]) == (2, 1)
    # HHI: (625000^2 + 250000^2 + 50000^2) / 925000^2 x 10000.
    assert totals["revenue_hhi"] == "5325.05"
    # 80% of positive profit is 240000: both earners are needed.
    assert totals["pareto_style_codes"] == ["ST-100", "ST-200"]
    assert result["excluded_cancelled"] == {
        "orders": 1, "revenue_cents": 5000, "order_codes": ["PO-4"]}
    assert result["omitted"]["styles"] == 0


def test_rank_by_ratio_and_top_truncation_foots(factory: Cli) -> None:
    seed_book(factory)
    # By margin % and per garment the shirt (50.00%, 250.00) beats
    # the tee (28.00%, 175.00) despite earning fewer cents.
    for rank_by in ("margin_pct", "per_garment"):
        result = factory.ok(
            "buyer profitability", key="B-01", rank_styles=True, rank_by=rank_by)
        assert [row["style_code"] for row in result["styles"]] == [
            "ST-200", "ST-100", "ST-300"], rank_by
    by_revenue = factory.ok(
        "buyer profitability", key="B-01", rank_styles=True, rank_by="revenue")
    assert [row["style_code"] for row in by_revenue["styles"]] == [
        "ST-100", "ST-200", "ST-300"]
    top = factory.ok("buyer profitability", key="B-01", rank_styles=True, top=1)
    assert [row["style_code"] for row in top["styles"]] == ["ST-100"]
    assert top["shown_styles"] == 1
    # Omitted styles are summed, so shown + omitted foots to totals.
    assert top["omitted"] == {
        "styles": 2, "style_codes": ["ST-200", "ST-300"],
        "revenue_cents": 300000, "profit_cents": 114500}
    assert top["totals"]["profit_cents"] == 175000 + 114500


def test_exact_fraction_ties_share_a_rank(factory: Cli) -> None:
    factory.buyer("B-T", name="Tie Buyer")
    # Both styles earn exactly 25.00%: 10000/40000 and 20000/80000.
    for code, po, quantity in (("ST-A", "PO-A", 100), ("ST-B", "PO-B", 200)):
        factory.style(code, name=code, target_cost_cents="3.00")
        factory.purchase_order(
            po, buyer_id="B-T", style_id=code, quantity=quantity,
            unit_price_cents="4.00", order_date="2026-02-01",
            ship_date="2026-05-01",
        )
    result = factory.ok(
        "buyer profitability", key="B-T", rank_styles=True, rank_by="margin_pct")
    # Tied at rank 1; deterministic order puts more profit first.
    assert [(row["style_code"], row["rank"], row["tied"]) for row in result["styles"]] == [
        ("ST-B", 1, True), ("ST-A", 1, True)]
    by_margin = factory.ok("buyer profitability", key="B-T", rank_styles=True)
    assert [(row["style_code"], row["rank"], row["tied"]) for row in by_margin["styles"]] == [
        ("ST-B", 1, False), ("ST-A", 2, False)]


def test_eur_half_up_mixed_currency_and_uncosted(factory: Cli) -> None:
    factory.buyer("B-EUR", name="Euro Buyer", currency="EUR")
    factory.purchase_order(
        "PO-EUR", buyer_id="B-EUR", quantity=10,
        order_date="2026-02-01", ship_date="2026-05-02",
    )
    factory.create(
        "cost-actual", po_id="PO-EUR", amount_cents="100.01",
        recorded_date="2026-03-02",
    )
    mixed = factory.negative("buyer profitability", key="B-EUR", rank_styles=True)
    assert mixed["verdict"] == "mixed_currency" and mixed["fx_rate"] == ""
    (row,) = mixed["styles"]
    # Revenue 10 x 625 = 6250 EUR cents; cost 10001 USD cents
    # (actuals above target 10 x 450); no profit across currencies.
    assert (row["revenue_cents"], row["cost_usd_cents"]) == (6250, 10001)
    assert (row["cost_cents"], row["profit_cents"], row["rank"]) == (None, None, None)
    assert row["verdict"] == "mixed_currency"
    # Half-up once on the style leg: 10001 x 0.925 = 9250.925 -> 9251.
    converted = factory.negative(
        "buyer profitability", key="B-EUR", rank_styles=True, fx_rate="0.925")
    assert converted["verdict"] == "loss"
    (row,) = converted["styles"]
    assert (row["cost_cents"], row["profit_cents"]) == (9251, 6250 - 9251)
    assert converted["totals"]["profit_cents"] == -3001
    # A style with no target and no actuals states no profit and
    # ranks last; the book total is withheld as incomplete.
    factory.style("ST-0", name="Uncosted", target_cost_cents="0.00")
    factory.purchase_order(
        "PO-9", style_id="ST-0", quantity=100,
        order_date="2026-02-01", ship_date="2026-05-10",
    )
    incomplete = factory.negative("buyer profitability", key="B-01", rank_styles=True)
    assert incomplete["verdict"] == "incomplete_costs"
    assert [row["style_code"] for row in incomplete["styles"]] == ["ST-100", "ST-0"]
    uncosted = incomplete["styles"][1]
    assert (uncosted["rank"], uncosted["profit_cents"]) == (None, None)
    assert (uncosted["uncosted_orders"], uncosted["verdict"]) == (1, "uncosted")
    assert incomplete["totals"]["profit_cents"] is None
    # Seeded PO-1 alone is costed: 625000 - 450000 = 175000.
    assert incomplete["totals"]["costed_profit_cents"] == 175000


def test_default_leaf_unchanged_and_ranking_refusals(factory: Cli) -> None:
    plain = factory.ok("buyer profitability", key="B-01")
    assert "mode" not in plain and "styles" not in plain
    assert plain["revenue_cents"] == 625000
    for fields in (
        {"rank_by": "revenue"},
        {"top": 2},
        {"rank_styles": True, "top": 101},
        {"rank_styles": True, "top": -1},
        {"rank_styles": True, "forecast_months": 1},
        {"rank_styles": True, "fx_scenarios": "base=1"},
        {"rank_styles": True, "fx_rate": "0.90"},
        {"rank_styles": True, "fx_rate": "0"},
    ):
        refused = factory.unusable("buyer profitability", key="B-01", **fields)
        assert refused["error"] == "out_of_range", fields
    bad = factory.unusable(
        "buyer profitability", key="B-01", rank_styles=True, rank_by="bogus")
    assert bad["error"] == "bad_choice"
    factory.buyer("B-EMPTY", name="Empty Buyer")
    empty = factory.negative("buyer profitability", key="B-EMPTY", rank_styles=True)
    assert empty["verdict"] == "no_orders" and empty["styles"] == []
    assert empty["totals"]["profit_cents"] == 0
    assert empty["totals"]["revenue_hhi"] is None
